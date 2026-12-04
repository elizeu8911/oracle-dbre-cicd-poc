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
3. **Step 2 — Baseline Hydration from Amazon S3 (`run_oracle_test.py`)**: Once static checks pass, the runner pulls `baseline_dump.sql` from `s3://cicd-poc-elizeu` via `boto3`.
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
│   └── db-cicd.yml                         # GitHub Actions PR & manual demo pipeline
├── docs/images/
│   ├── architecture_flow.jpg               # End-to-end AWS & GitHub Actions POC diagram
│   ├── pipeline_scenarios.jpg              # Fast-fail vs. compliant PR swimlane diagram
│   └── enterprise_exadata_architecture.jpg # Target Oracle Database@AWS (Exadata) diagram
├── scripts/
│   ├── validate_sql.py                     # Static SQL standards (STD-01..05) & risk linter (RISK-01..03)
│   ├── run_oracle_test.py                  # python-oracledb (thin mode) S3 baseline + migration runner
│   └── send_report.py                      # Optional SMTP email notifier with attachments
├── sql/
│   ├── baseline/baseline_dump.sql          # Baseline schema uploaded to S3
│   └── migrations/RITM00001_sample_change.sql
├── terraform/                              # Ephemeral VPC, S3, and Single-AZ RDS Oracle SE2
│   ├── providers.tf
│   ├── variables.tf
│   ├── network.tf
│   ├── storage.tf
│   ├── database.tf
│   ├── outputs.tf
│   └── terraform.tfvars.example
└── README.md
```

---

## Enforced Standards & DBRE Risk Guardrails

### Application Naming & DDL Rules (Blocking)
| Rule ID | Standard | Enforcement Details |
| :--- | :--- | :--- |
| **STD-01** | Object Name Length | Tables, views, indexes, sequences, triggers, procedures, constraints, and schemas must be `<= 30` characters. |
| **STD-02** | Column Name Length | All column names must be `<= 30` characters. |
| **STD-03** | Column Suffix Convention | Every column must end with `_ID`, `_NAME`, `_TEXT`, or `_QTY` (case-insensitive). |
| **STD-04** | Safe `NOT NULL` Addition | `ALTER TABLE ... ADD` with `NOT NULL` must specify a `DEFAULT` clause in the same statement (leverages Oracle 11g+/19c metadata-only fast add). |
| **STD-05** | Idempotent Index Lifecycle | Every `CREATE [UNIQUE] INDEX` must be preceded by `DROP INDEX <name>;` (`ORA-01418` is gracefully ignored on first creation). |

### DBRE Operational Risk Guardrails
| Risk ID | Severity | Condition & Reliability Rationale |
| :--- | :--- | :--- |
| **RISK-01** | **HIGH RISK (Blocks PR)** | `DROP TABLE` or `TRUNCATE TABLE` detected — prevents accidental data loss. |
| **RISK-02** | **HIGH RISK (Blocks PR)** | `UPDATE` or `DELETE` without a `WHERE` clause — prevents full-table data corruption and undo tablespace exhaustion. |
| **RISK-03** | **WARNING (Review Flag)** | `ALTER TABLE ... MODIFY`, `DROP COLUMN`, or `ADD CONSTRAINT` without `NOVALIDATE` — flags exclusive TM table locks or full-table validation scans on large tables. |

---

## End-to-End Setup & Cost-Minimal Demo Workflow

### 1. Launch GitHub Codespaces & Configure AWS Credentials
Open this repository in **GitHub Codespaces** (Terraform, Python 3.12, and AWS CLI work out of the box). Configure an IAM user/role in AWS Account `656118373769` with permissions for VPC, RDS, and S3:

```bash
aws configure
```

### 2. Provision Ephemeral AWS Infrastructure (Before Demo / Testing)
> **Cost Strategy:** RDS for Oracle SE2 (`License Included`, Single-AZ `db.t3.small`) costs only a few cents per hour while running. Run `terraform apply` before testing/interviews and `terraform destroy` right after.

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars to set a strong db_password

terraform init
terraform apply -auto-approve
```

Note the outputs (`rds_address`, `rds_port`, `rds_service_name`, `s3_bucket_name`).

### 3. Upload Baseline SQL Script to S3
```bash
cd ..
aws s3 cp sql/baseline/baseline_data.sql s3://cicd-poc-elizeu/baseline_data.sql
```

### 4. Configure GitHub Actions Secrets
In your GitHub repository, navigate to **Settings -> Secrets and variables -> Actions** and add:

| Secret Name | Value / Source |
| :--- | :--- |
| `AWS_ACCESS_KEY_ID` | IAM Access Key with `s3:GetObject` on `cicd-poc-elizeu` |
| `AWS_SECRET_ACCESS_KEY` | IAM Secret Key |
| `AWS_REGION` | `us-east-1` (or your deployed region) |
| `S3_BUCKET_NAME` | `cicd-poc-elizeu` |
| `DUMP_FILE_NAME` | `baseline_data.sql` |
| `DB_HOST` | `terraform output -raw rds_address` |
| `DB_PORT` | `1521` |
| `DB_SERVICE_NAME` | `ORCL` |
| `DB_USER` | `dbadmin` |
| `DB_PASSWORD` | Password set in `terraform.tfvars` |
| `NOTIFY_EMAIL` | `elizeu_sferreira@hotmail.com` *(optional)* |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` | Optional SMTP credentials for email delivery |

### 5. Trigger a Ticket Pull Request Demo
```bash
git checkout -b RITM00001
# Edit or add a SQL file in sql/migrations/
git add sql/migrations/RITM00001_sample_change.sql
git commit -m "RITM00001: Add order shipment tracking table and channel column"
git push -u origin RITM00001
```
Open a Pull Request on GitHub. Watch the **DBRE Oracle CI/CD** workflow lint the SQL, hydrate `RITM00001` on RDS Oracle from S3, execute the migration, and publish `test_lint_report.txt` as a downloadable build artifact.

### 6. Tear Down Infrastructure Immediately After Demo
```bash
cd terraform
terraform destroy -auto-approve
```

---

## Production Architecture Mapping (Scaling POC to Enterprise Exadata on AWS)

![Enterprise Production Target: Oracle Database@AWS (Exadata) CI/CD & SRE](docs/images/enterprise_exadata_architecture.jpg)

During an architectural discussion, each component of this lightweight POC maps directly to an enterprise **Oracle Exadata on AWS (`Oracle Database@AWS`)** production platform:

1. **Identity & Multi-Environment IaC (`OpenTofu + Terramate`)**: GitHub Actions authenticates via short-lived **AWS IAM OIDC** tokens (eliminating static IAM keys), while Terramate orchestrates DRY OpenTofu stacks with drift detection across Dev, Stage, and Prod accounts.
2. **Private Execution Plane (`Amazon EKS` + `AWS Secrets Manager`)**: Self-hosted ephemeral runners inside private AWS subnets fetch rotated credentials from AWS Secrets Manager and execute **Liquibase / Flyway** migrations (leveraging Edition-Based Redefinition and `DBMS_REDEFINITION`) plus **utPLSQL** unit tests and SQL Plan Management (SPM) regression gates.
3. **Database Isolation at Scale (`Oracle Database@AWS` Exadata CDB/PDB)**: Runners connect privately over **AWS Transit Gateway (`TCPS:2484`)** to Exadata client subnets. Instead of schema-level isolation on RDS SE2, CI pipelines spin up instant copy-on-write **Exadata Snapshot Thin-Clone PDBs** (`RITM00001`) cloned from a standby/test master while the Production PDB remains protected by Data Guard and GoldenGate.
4. **Full-Stack DBRE Observability (`OEM 13c` + `Dash0`)**: Deep Oracle wait-interface, ASH/AWR, and row-lock telemetry from **Oracle Enterprise Manager 13c** is paired with **Dash0** OpenTelemetry traces, CI/CD deployment markers, and automated SLO burn-rate alerts.

| Capability | Lightweight POC Implementation | Enterprise Production Target (`Oracle Database@AWS`) |
| :--- | :--- | :--- |
| **IaC & Multi-Env Orchestration** | Standalone **Terraform** root module managing ephemeral VPC, S3, and RDS. | **OpenTofu + Terramate** orchestrating DRY stacks across Dev/Stage/Prod accounts, drift detection, OIDC federation (no static AWS keys), and blast-radius isolation. |
| **Database Platform & Isolation** | Single-AZ **Amazon RDS for Oracle SE2** creating ephemeral `<TICKET_ID>` schemas (`RITM00001`). | **Oracle Database@AWS (Exadata Infrastructure)** using **Multitenant CDB/PDB** thin clones (instant copy-on-write snapshot PDBs per CI pipeline/ticket) with Data Guard & GoldenGate. |
| **Schema Migration Engine** | Custom Python runner (`run_oracle_test.py`) executing ordered SQL scripts. | **Liquibase** or **Flyway** tracking cryptographic checksums (`DATABASECHANGELOG`), rollback scripts, Edition-Based Redefinition (EBR), and `DBMS_REDEFINITION` for zero-downtime DDL. |
| **SQL Quality & Automated Testing** | Python regex/AST static checks (`validate_sql.py`) enforcing `STD-01..05` and `RISK-01..03`. | Static analysis combined with **utPLSQL** unit testing for PL/SQL packages, SQL Plan Management (SPM) regression checks, and automated `EXPLAIN PLAN` cost gates. |
| **Network Security** | Publicly accessible ephemeral