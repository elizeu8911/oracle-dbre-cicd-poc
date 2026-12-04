#!/usr/bin/env python3
"""
run_oracle_test.py
Executes isolated schema testing on Amazon RDS for Oracle using python-oracledb (thin mode):
1. Dynamically discovers the live RDS Oracle endpoint via boto3 (when DB_HOST is omitted/AUTO).
2. Derives clean uppercase Oracle schema/user from the Git ticket branch (e.g., RITM00001).
3. Recreates the isolated ticket user with least-privilege DDL/DML grants.
4. Downloads baseline_data.sql from S3 and hydrates the ticket schema.
5. Executes validated PR migration SQL scripts and appends results to test_lint_report.txt.
"""

import argparse
import os
import re
import secrets
import string
import sys
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError
import oracledb


def get_env_default(name: str, default: str) -> str:
    """Return stripped env var value, falling back to default if unset OR empty string."""
    val = os.environ.get(name, "").strip()
    return val if val else default


def discover_rds_endpoint(aws_region: str, db_identifier: str) -> tuple[str, int, str]:
    """Query AWS RDS API for the live endpoint address, port, and status of db_identifier."""
    rds = boto3.client("rds", region_name=aws_region)
    try:
        resp = rds.describe_db_instances(DBInstanceIdentifier=db_identifier)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        if code == "DBInstanceNotFound":
            raise RuntimeError(
                f"RDS instance '{db_identifier}' not found in {aws_region}. "
                f"Run 'terraform apply' before executing database tests."
            ) from exc
        raise

    instances = resp.get("DBInstances", [])
    if not instances:
        raise RuntimeError(f"RDS API returned no instances for identifier '{db_identifier}'.")

    inst = instances[0]
    status = inst.get("DBInstanceStatus", "unknown")
    endpoint = inst.get("Endpoint")
    if not endpoint or not endpoint.get("Address"):
        raise RuntimeError(
            f"RDS instance '{db_identifier}' is currently in status '{status}' and has no endpoint yet. "
            f"Wait until status is 'available' and re-run."
        )

    return endpoint["Address"], int(endpoint.get("Port", 1521)), status


def derive_schema_name(branch_name: str) -> str:
    """Sanitize branch name (e.g., feature/RITM00001-add-col -> RITM00001) to <=30 char Oracle user."""
    base = branch_name.split("/")[-1]
    match = re.match(r"^((?:RITM|CHG)[A-Za-z0-9_]*)", base, re.IGNORECASE)
    raw = match.group(1) if match else re.sub(r"[^A-Za-z0-9_]", "_", base)
    schema = raw.upper()[:30]
    if not schema or not schema[0].isalpha():
        schema = f"T_{schema}"[:30]
    return schema


def split_sql_statements(sql_text: str) -> list[str]:
    """Split SQL file into executable statements (strip comments, split on ';' or standalone '/')."""
    sql_text = re.sub(r"/\*.*?\*/", "", sql_text, flags=re.DOTALL)
    sql_text = re.sub(r"--[^\n]*", "", sql_text)
    sql_text = re.sub(r"^\s*/\s*$", ";", sql_text, flags=re.MULTILINE)
    return [s.strip() for s in sql_text.split(";") if s.strip()]


def generate_temp_password(length: int = 20) -> str:
    alphabet = string.ascii_letters + string.digits
    return "Tmp_" + "".join(secrets.choice(alphabet) for _ in range(length)) + "1"


def recreate_ticket_schema(cursor: oracledb.Cursor, schema_name: str) -> None:
    """Drop existing ticket user if present and create a clean isolated user."""
    try:
        cursor.execute(f"DROP USER {schema_name} CASCADE")
    except oracledb.DatabaseError as exc:
        err_obj, = exc.args
        if err_obj.code != 1918:  # ORA-01918: user does not exist
            raise

    temp_pw = generate_temp_password()
    cursor.execute(
        f'CREATE USER {schema_name} IDENTIFIED BY "{temp_pw}" '
        f"DEFAULT TABLESPACE USERS QUOTA UNLIMITED ON USERS"
    )
    cursor.execute(
        f"GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, "
        f"CREATE SEQUENCE, CREATE PROCEDURE, CREATE TRIGGER TO {schema_name}"
    )


def execute_script(cursor: oracledb.Cursor, sql_text: str, label: str, logs: list[str]) -> None:
    """Execute each statement in sql_text, gracefully ignoring ORA-01418 on DROP INDEX."""
    statements = split_sql_statements(sql_text)
    logs.append(f"[{label}] Executing {len(statements)} statement(s)...")

    for idx, stmt in enumerate(statements, start=1):
        preview = " ".join(stmt.split())[:90]
        is_drop_index = bool(re.match(r"^DROP\s+INDEX\b", preview, re.IGNORECASE))
        try:
            cursor.execute(stmt)
            logs.append(f"  ({idx}/{len(statements)}) [OK] {preview}")
        except oracledb.DatabaseError as exc:
            err_obj, = exc.args
            if is_drop_index and err_obj.code == 1418:
                # STD-05 requires DROP INDEX prior to CREATE INDEX; ignore missing index on first create
                logs.append(f"  ({idx}/{len(statements)}) [OK - ORA-01418 ignored] {preview}")
            else:
                logs.append(f"  ({idx}/{len(statements)}) [ERROR - ORA-{err_obj.code:05d}] {preview}")
                logs.append(f"      Detail: {err_obj.message.strip()}")
                raise


def append_report(report_path: str, lines: list[str]) -> None:
    text = "\n".join(lines) + "\n"
    with open(report_path, "a", encoding="utf-8") as f:
        f.write(text)
    print(text)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run isolated schema test on RDS Oracle.")
    parser.add_argument("sql_files", nargs="+", help="Validated PR SQL files to execute")
    parser.add_argument("--branch", required=True, help="Git branch name (e.g., RITM00001)")
    parser.add_argument("--report", default="test_lint_report.txt", help="Report file to append results")
    parser.add_argument("--keep-schema", action="store_true", help="Retain ticket schema after run for live inspection")
    args = parser.parse_args()

    # Read optional/defaultable settings safely (handles empty "" passed by unset GitHub Secrets/Vars)
    aws_region = get_env_default("AWS_REGION", "us-east-1")
    s3_bucket = get_env_default("S3_BUCKET_NAME", "cicd-poc-elizeu")
    dump_key = get_env_default("DUMP_FILE_NAME", "baseline_data.sql")
    db_identifier = get_env_default("DB_IDENTIFIER", "dbre-poc-oracle-se2")
    db_service = get_env_default("DB_SERVICE_NAME", "ORCL")
    db_user = get_env_default("DB_USER", "dbadmin")

    raw_port = get_env_default("DB_PORT", "1521")
    try:
        db_port = int(raw_port)
    except ValueError:
        append_report(
            args.report,
            [f"[CONFIG ERROR] Invalid DB_PORT value '{raw_port}'. Expected integer (e.g., 1521)."],
        )
        return 1

    # Validate strictly required secrets upfront (DB_HOST is no longer required!)
    required_vars = ["DB_PASSWORD", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]
    missing = [v for v in required_vars if not os.environ.get(v, "").strip()]
    if missing:
        append_report(
            args.report,
            [
                "=" * 76,
                "ORACLE RDS ISOLATED SCHEMA EXECUTION REPORT",
                f"Timestamp (UTC) : {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
                "=" * 76,
                f"[CONFIG ERROR] Missing or empty GitHub Actions Secrets: {', '.join(missing)}",
                "Verify Repository Settings -> Secrets and variables -> Actions -> Secrets.",
            ],
        )
        return 1

    db_password = os.environ["DB_PASSWORD"].strip()
    configured_host = os.environ.get("DB_HOST", "").strip()

    schema_name = derive_schema_name(args.branch)
    logs = [
        "=" * 76,
        "ORACLE RDS ISOLATED SCHEMA EXECUTION REPORT",
        f"Timestamp (UTC) : {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Branch / Schema : {args.branch} -> {schema_name}",
        f"Baseline Source : s3://{s3_bucket}/{dump_key}",
    ]

    try:
        # 1. Resolve RDS Hostname (explicit DB_HOST override OR dynamic boto3 discovery)
        if configured_host and configured_host.upper() != "AUTO":
            db_host = configured_host.split(":")[0]
            logs.append(f"RDS Endpoint    : {db_host}:{db_port}/{db_service} (from DB_HOST variable)")
        else:
            db_host, discovered_port, rds_status = discover_rds_endpoint(aws_region, db_identifier)
            if not os.environ.get("DB_PORT", "").strip():
                db_port = discovered_port
            logs.append(
                f"RDS Endpoint    : {db_host}:{db_port}/{db_service} "
                f"(auto-discovered from '{db_identifier}', status: {rds_status})"
            )
        logs.append("=" * 76)

        # 2. Download baseline SQL from S3
        s3 = boto3.client("s3", region_name=aws_region)
        baseline_obj = s3.get_object(Bucket=s3_bucket, Key=dump_key)
        baseline_sql = baseline_obj["Body"].read().decode("utf-8")
        logs.append(f"[S3] Downloaded baseline '{dump_key}' ({len(baseline_sql)} bytes).")

        # 3. Connect to RDS Oracle using python-oracledb Thin Mode (no Instant Client needed)
        dsn = f"{db_host}:{db_port}/{db_service}"
        with oracledb.connect(user=db_user, password=db_password, dsn=dsn) as conn:
            with conn.cursor() as cur:
                recreate_ticket_schema(cur, schema_name)
                logs.append(f"[SCHEMA] Provisioned clean Oracle user/schema '{schema_name}'.")

                cur.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {schema_name}")
                execute_script(cur, baseline_sql, "BASELINE", logs)

                for sql_file in args.sql_files:
                    with open(sql_file, "r", encoding="utf-8") as f:
                        pr_sql = f.read()
                    execute_script(cur, pr_sql, f"MIGRATION:{sql_file}", logs)

                if not args.keep_schema:
                    cur.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {db_user.upper()}")
                    cur.execute(f"DROP USER {schema_name} CASCADE")
                    logs.append(f"[CLEANUP] Dropped temporary schema '{schema_name}'.")

                conn.commit()
                logs.append("[RESULT] EXECUTION STATUS: SUCCESS (All statements committed cleanly).")

    except Exception as exc:
        logs.append("=" * 76)
        logs.append(f"[RESULT] EXECUTION STATUS: FAILED -> {exc}")
        append_report(args.report, logs)
        return 1

    append_report(args.report, logs)
    return 0


if __name__ == "__main__":
    sys.exit(main())