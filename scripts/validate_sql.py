#!/usr/bin/env python3
"""
validate_sql.py
Static SQL linter enforcing Oracle naming standards (STD-01..STD-05)
and DBRE operational risk guardrails (RISK-01..RISK-03).
"""

import argparse
import os
import re
import sys
from datetime import datetime, timezone

VALID_COLUMN_SUFFIXES = ("_ID", "_NAME", "_TEXT", "_QTY")
SQL_KEYWORDS = {
    "CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK",
    "REFERENCES", "DEFAULT", "NOT", "NULL", "ENABLE", "NOVALIDATE"
}


def strip_comments(sql_text: str) -> str:
    """Remove block (/* ... */) and single-line (--) SQL comments."""
    sql_text = re.sub(r"/\*.*?\*/", "", sql_text, flags=re.DOTALL)
    sql_text = re.sub(r"--[^\n]*", "", sql_text)
    return sql_text


def split_statements(sql_text: str) -> list[str]:
    """Split SQL script into individual statements separated by semicolons or standalone '/'."""
    cleaned = strip_comments(sql_text)
    cleaned = re.sub(r"^\s*/\s*$", ";", cleaned, flags=re.MULTILINE)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def clean_identifier(raw_name: str) -> str:
    """Strip schema prefix and quotes from an Oracle identifier."""
    name = raw_name.strip().strip('"')
    if "." in name:
        name = name.split(".")[-1].strip('"')
    return name


def check_col_standards(col_name: str, file_path: str, errors: list[str]) -> None:
    """Validate STD-02 (<= 30 chars) and STD-03 (approved suffix) for a column."""
    if len(col_name) > 30:
        errors.append(
            f"[STD-02][FAIL] {file_path}: Column '{col_name}' is {len(col_name)} chars (max 30)."
        )
    if not col_name.upper().endswith(VALID_COLUMN_SUFFIXES):
        errors.append(
            f"[STD-03][FAIL] {file_path}: Column '{col_name}' must end with one of {VALID_COLUMN_SUFFIXES}."
        )


def parse_column_clauses(body: str) -> list[str]:
    """Split comma-delimited column/constraint clauses while respecting nested parentheses."""
    clauses, current, depth = [], [], 0
    for ch in body:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            clauses.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        clauses.append("".join(current).strip())
    return clauses


def lint_file(file_path: str) -> tuple[list[str], list[str], list[str]]:
    """Return (std_errors, high_risks, warnings) for a single SQL file."""
    errors: list[str] = []
    high_risks: list[str] = []
    warnings: list[str] = []

    with open(file_path, "r", encoding="utf-8") as f:
        raw_sql = f.read()

    statements = split_statements(raw_sql)
    dropped_indexes: set[str] = set()

    for stmt in statements:
        norm = " ".join(stmt.split())
        upper = norm.upper()

        # --- DBRE Risk Guardrails ---
        if re.match(r"^(DROP\s+TABLE|TRUNCATE\s+TABLE)\b", upper):
            high_risks.append(
                f"[RISK-01][HIGH RISK] {file_path}: Destructive DDL detected -> '{norm[:80]}'"
            )

        if re.match(r"^(UPDATE|DELETE)\b", upper) and not re.search(r"\bWHERE\b", upper):
            high_risks.append(
                f"[RISK-02][HIGH RISK] {file_path}: Unbounded UPDATE/DELETE without WHERE -> '{norm[:80]}'"
            )

        if re.match(r"^ALTER\s+TABLE\b", upper):
            if re.search(r"\bMODIFY\b", upper) or re.search(r"\bDROP\s+COLUMN\b", upper):
                warnings.append(
                    f"[RISK-03][WARNING/REVIEW REQUIRED] {file_path}: Locking/rewrite DDL (MODIFY/DROP COLUMN) -> '{norm[:80]}'"
                )
            if re.search(r"\bADD\s+(CONSTRAINT\b.*)?(FOREIGN\s+KEY|CHECK|PRIMARY\s+KEY|UNIQUE)\b", upper):
                if "NOVALIDATE" not in upper:
                    warnings.append(
                        f"[RISK-03][WARNING/REVIEW REQUIRED] {file_path}: ADD CONSTRAINT without NOVALIDATE -> '{norm[:80]}'"
                    )

        # --- Track DROP INDEX for STD-05 ---
        drop_idx_match = re.match(r"^DROP\s+INDEX\s+([A-Za-z0-9_.\"$#]+)", norm, re.IGNORECASE)
        if drop_idx_match:
            idx_name = clean_identifier(drop_idx_match.group(1))
            dropped_indexes.add(idx_name.upper())
            if len(idx_name) > 30:
                errors.append(
                    f"[STD-01][FAIL] {file_path}: Object '{idx_name}' exceeds 30 chars ({len(idx_name)})."
                )
            continue

        # --- STD-01: Object Name Length (<= 30 chars) ---
        obj_patterns = [
            r"^CREATE\s+(?:OR\s+REPLACE\s+)?(?:UNIQUE\s+)?(TABLE|VIEW|INDEX|SEQUENCE|TRIGGER|PROCEDURE|SCHEMA)\s+([A-Za-z0-9_.\"$#]+)",
            r"^ALTER\s+TABLE\s+([A-Za-z0-9_.\"$#]+)",
        ]
        for pat in obj_patterns:
            m = re.match(pat, norm, re.IGNORECASE)
            if m:
                obj_name = clean_identifier(m.group(m.lastindex))
                if len(obj_name) > 30:
                    errors.append(
                        f"[STD-01][FAIL] {file_path}: Object '{obj_name}' is {len(obj_name)} chars (max 30)."
                    )

        for cname in re.findall(r"\bCONSTRAINT\s+([A-Za-z0-9_\"$#]+)", norm, re.IGNORECASE):
            cname_clean = clean_identifier(cname)
            if len(cname_clean) > 30:
                errors.append(
                    f"[STD-01][FAIL] {file_path}: Constraint '{cname_clean}' is {len(cname_clean)} chars (max 30)."
                )

        # --- STD-05: CREATE [UNIQUE] INDEX must follow DROP INDEX ---
        create_idx = re.match(
            r"^CREATE\s+(?:UNIQUE\s+)?INDEX\s+([A-Za-z0-9_.\"$#]+)\s+ON\b",
            norm,
            re.IGNORECASE,
        )
        if create_idx:
            idx_name = clean_identifier(create_idx.group(1))
            if idx_name.upper() not in dropped_indexes:
                errors.append(
                    f"[STD-05][FAIL] {file_path}: CREATE INDEX '{idx_name}' must be preceded by 'DROP INDEX {idx_name};'."
                )

        # --- STD-02 & STD-03 on CREATE TABLE columns ---
        create_tbl = re.match(
            r"^CREATE\s+TABLE\s+[A-Za-z0-9_.\"$#]+\s*\((.*)\)",
            norm,
            re.IGNORECASE,
        )
        if create_tbl:
            for clause in parse_column_clauses(create_tbl.group(1)):
                first_tok = clause.split()[0].strip('"') if clause.split() else ""
                if first_tok and first_tok.upper() not in SQL_KEYWORDS:
                    check_col_standards(first_tok, file_path, errors)

        # --- STD-02, STD-03 & STD-04 on ALTER TABLE ... ADD ---
        alter_add = re.match(
            r"^ALTER\s+TABLE\s+[A-Za-z0-9_.\"$#]+\s+ADD\s+(.*)",
            norm,
            re.IGNORECASE,
        )
        if alter_add:
            add_body = alter_add.group(1).strip()
            if re.match(r"^(CONSTRAINT|PRIMARY|FOREIGN|UNIQUE|CHECK)\b", add_body, re.IGNORECASE):
                continue

            if add_body.startswith("(") and add_body.endswith(")"):
                col_defs = parse_column_clauses(add_body[1:-1])
            else:
                col_defs = [add_body]

            for col_def in col_defs:
                tokens = col_def.split()
                if not tokens or tokens[0].upper() in SQL_KEYWORDS:
                    continue
                col_name = clean_identifier(tokens[0])
                check_col_standards(col_name, file_path, errors)

                col_upper = col_def.upper()
                if re.search(r"\bNOT\s+NULL\b", col_upper) and not re.search(r"\bDEFAULT\b", col_upper):
                    errors.append(
                        f"[STD-04][FAIL] {file_path}: ALTER TABLE ADD NOT NULL column '{col_name}' must specify a DEFAULT value."
                    )

    return errors, high_risks, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Oracle SQL standards and DBRE guardrails.")
    parser.add_argument("sql_files", nargs="+", help="SQL migration files to validate")
    parser.add_argument("--report", default="test_lint_report.txt", help="Output lint report file")
    parser.add_argument(
        "--allow-high-risk",
        action="store_true",
        help="Allow HIGH RISK statements (RISK-01/RISK-02) without failing exit code",
    )
    args = parser.parse_args()

    all_errors, all_high_risks, all_warnings = [], [], []
    checked_files = []

    for path in args.sql_files:
        if not os.path.isfile(path):
            print(f"Skipping missing file: {path}")
            continue
        checked_files.append(path)
        errs, risks, warns = lint_file(path)
        all_errors.extend(errs)
        all_high_risks.extend(risks)
        all_warnings.extend(warns)

    passed = len(all_errors) == 0 and (args.allow_high_risk or len(all_high_risks) == 0)
    status_str = "PASSED" if passed else "FAILED"

    lines = [
        "=" * 76,
        "DBRE ORACLE SQL STANDARDS & RISK GUARDRAILS REPORT",
        f"Timestamp (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Files Checked  : {', '.join(checked_files) if checked_files else 'None'}",
        f"Validation Gate: {status_str}",
        "=" * 76,
        "",
        f"1. Naming & DDL Standards Violations (Blocking): {len(all_errors)}",
        *(all_errors if all_errors else ["   None"]),
        "",
        f"2. DBRE High-Risk Guardrails (Blocking unless overridden): {len(all_high_risks)}",
        *(all_high_risks if all_high_risks else ["   None"]),
        "",
        f"3. DBRE Review Warnings (Non-blocking): {len(all_warnings)}",
        *(all_warnings if all_warnings else ["   None"]),
        "",
    ]

    report_content = "\n".join(lines)
    with open(args.report, "w", encoding="utf-8") as f:
        f.write(report_content)

    print(report_content)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())