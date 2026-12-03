# Oracle DBRE CI/CD Guardrails & Ephemeral Schema Testing POC

An interview-ready **Database Reliability Engineering (DBRE)** Proof of Concept built on **GitHub Actions**, **Terraform**, **AWS S3**, and **Amazon RDS for Oracle (SE2 License Included)**.

Every Pull Request from a ticket branch (`RITM*` / `CHG*`) automatically runs two gates before a DBA or peer merges database changes:
1. **Static SQL Standards & DBRE Risk Guardrails (`scripts/validate_sql.py`)**: Enforces naming conventions (`<= 30` chars, column domain suffixes), safe online DDL (`NOT NULL` with `DEFAULT`, `NOVALIDATE` constraint checks), and blocks destructive DDL/unbounded DML.
2. **Isolated Schema Verification on RDS Oracle (`scripts/run_oracle_test.py`)**: Connects via `python-oracledb` in **Thin Mode** (zero Oracle Instant Client dependency), creates an isolated uppercase schema named after the ticket (`RITM00001`), hydrates a fresh baseline schema from S3, and executes the PR's SQL scripts transactionally.

---

## Architecture & Execution Flow

### End-to-End Pipeline & Ephemeral AWS Topology

![DBRE Oracle CI/CD End-to-End Architecture & Execution Flow](docs/images/architecture_flow.jpg)

1. **Developer Workflow (`GitHub Codespaces`)**: The engineer creates a ticket branch (`RITM00001`), commits Oracle DDL/DML changes under `sql/migrations/`, and opens a Pull Request. (Prior to live testing/demos, `terraform apply` provisions the ephemeral AWS VPC, Security Group, S3 bucket, and RDS for Oracle SE2 instance.)
2. **Step 1 — Static Standards & Risk Gate (`validate_sql.py`)**: GitHub Actions checks out the PR diff and inspects every SQL statement against naming rules (`STD-01..05`) and operational risk checks (`RISK-01..03`).
3. **Step 2 — Baseline Hydration from Amazon S3 (`run_oracle_test.py`)**: Once static checks pass, the runner pulls `baseline_dump.sql` from `s3://nc-poc-elizeu` via `boto3`.
4. **Step 2 (cont.) — Isolated Schema Execution on RDS Oracle**: Using `python-oracledb` in pure-Python Thin Mode over TCP `1521`, the runner drops/recreates an isolated uppercase schema (`RITM00001`), sets `CURRENT_SCHEMA = RITM00001`, applies the S3 baseline, and executes the PR migration scripts.
5. **Step 3 — Audit Artifact & Notification (`send_report.py`)**: Execution telemetry is appended to `test_lint_report.txt`, uploaded as a GitHub Actions build artifact alongside the SQL scripts, and optionally emailed via SMTP.

---

### Pipeline Execution Scenarios: Fast-Fail Gate vs. Compliant PR

![CI/CD Pipeline Scenarios: Blocked vs. Passing PR](docs/images/pipeline_scenarios.jpg)

* **Scenario A — Non-Compliant or High-Risk SQL (Fast-Fail Gate)**: If a PR contains a naming violation (e.g., missing `_ID`/`_NAME`/`_TEXT`/`_QTY` suffix or `ALTER TABLE ADD NOT NULL` without `DEFAULT`) or high-risk DDL/DML (`DROP TABLE`, `TRUNCATE TABLE`, or `UPDATE`/`DELETE` without `WHERE`), `validate_sql.py` terminates with a non-zero exit code. **Amazon RDS for Oracle is never contacted**, preventing unnecessary database load or locking, and the failure report is published immediately.
* **Scenario B — Compliant SQL (Isolated Schema Verification)**: When `validate_sql.py` passes, `run_oracle_test.py` provisions the clean `<TICKET_ID>` user, hydrates the baseline from S3, runs the migration transactionally (gracefully ignoring `ORA-01418` on `DROP INDEX` per `STD-05`), commits on success, and dispatches the passed audit report.

---

## Repository Structure

```text
├── .github/workflows/
│   └── db-cicd.yml                      # GitHub Actions PR & manual demo pipeline
├── docs/images/
│   ├── architecture_flow.png            # End-to-end AWS & GitHub Actions architecture diagram
│   └── pipeline_scenarios.png           # Fast-fail vs. compliant PR swimlane diagram
├── scripts/
│   ├── validate_sql.py                  # Static SQL standards (STD-01..05) & risk linter (RISK-01..03)
│   ├── run_oracle_test.py               # python-oracledb (thin mode) S3 baseline + migration runner
│   └── send_report.py                   # Optional SMTP email notifier with attachments
├── sql/
│   ├── baseline/baseline_dump.sql       # Baseline schema uploaded to S3
│   └── migrations/RITM00001_sample_change.sql
├── terraform/                           # Ephemeral VPC, S3, and Single-AZ RDS Oracle SE2
│   ├── providers.tf
│   ├── variables.tf
│   ├── network.tf
│   ├── storage.tf
│   ├── database.tf
│   ├── outputs.tf
│   └── terraform.tfvars.example
└── README.md