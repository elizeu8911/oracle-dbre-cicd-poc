# Oracle DBRE CI/CD Guardrails & Ephemeral Schema Testing POC

**Database Reliability Engineering (DBRE)** Proof of Concept built on **GitHub Actions**, **Terraform**, **AWS S3**, and **Amazon RDS for Oracle (SE2 License Included)**.

Every Pull Request from a ticket branch (`RITM*` / `CHG*`) automatically runs two gates before a DBA or peer merges database changes:
1. **Static SQL Standards & DBRE Risk Guardrails (`scripts/validate_sql.py`)**: Enforces naming conventions (`<= 30` chars, column domain suffixes), safe online DDL (`NOT NULL` with `DEFAULT`, `NOVALIDATE` constraint checks), and blocks destructive DDL/unbounded DML.
2. **Isolated Schema Verification on RDS Oracle (`scripts/run_oracle_test.py`)**: Connects via `python-oracledb` in **Thin Mode** (zero Oracle Instant Client dependency), creates an isolated uppercase schema named after the ticket (`RITM00001`), hydrates a fresh baseline schema from S3, and executes the PR's SQL scripts transactionally.

---

## Architecture & Execution Flow

### End-to-End Pipeline & Ephemeral AWS Topology

![DBRE Oracle CI/CD End-to-End Architecture & Execution Flow](docs/images/architecture_flow.jpg)

1. **Developer Workflow (`GitHub Codespaces`)**: The engineer creates a ticket branch (`RITM00001`), commits Oracle DDL/DML changes under `sql/migrations/`, and opens a Pull Request. (Prior to live testing/demos, `terraform apply` provisions the ephemeral AWS VPC, Security Group, S3 bucket, and RDS for Oracle SE2 instance.)
2. **Step 1 — Static Standards & Risk Gate (`validate_sql.py`)**: GitHub Actions checks out the PR diff and inspects every SQL statement against naming rules (`STD-01..05`) and operational risk checks (`RISK-01..03`).
3. **Step 2 — Baseline Hydration from Amazon S3 (`run_oracle_test.py`)**: Once static checks pass, the runner pulls `baseline_data.sql` from `s3://cicd-poc-elizeu` via `boto3`.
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
│   ├── baseline/baseline_data.sql          # Baseline schema uploaded to S3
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

### 1. Launch GitHub Codespaces, Verify CLI Tools & Configure AWS Credentials
Open this repository in **GitHub Codespaces**. First, verify that both **AWS CLI** and **Terraform** are installed and available in your container environment:

```bash
aws --version
terraform --version
```
*(If either command returns `command not found`, see the [PROBLEMS](#problems--troubleshooting) section below for one-step installation instructions.)*

Next, configure an IAM user/role in AWS Account `656118373769` with permissions for VPC, RDS, and S3 (or inject `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` via GitHub Codespaces Secrets):

```bash
aws configure
aws sts get-caller-identity
```

### 2. Provision Ephemeral AWS Infrastructure (Before Demo / Testing)
> **Cost Strategy:** RDS for Oracle SE2 (`License Included`, Single-AZ `db.t3.small`) costs only a few cents per hour while running. Run `terraform apply` before testing/interviews and `terraform destroy` right after.

```bash
cd terraform
terraform init
terraform apply -auto-approve
```

Note the outputs (`rds_address`, `rds_port`, `rds_service_name`, `s3_bucket_name`).

### 3. Upload Baseline SQL Script to S3
```bash
cd ..
aws s3 cp sql/baseline/baseline_data.sql s3://cicd-poc-elizeu/baseline_data.sql
```

### 4. Configure GitHub Actions Secrets & Variables
In your GitHub repository, navigate to **Settings -> Secrets and variables -> Actions** and configure:

| Name | Tab (`Secrets` vs `Variables`) | Value / Source |
| :--- | :--- | :--- |
| `AWS_ACCESS_KEY_ID` | **Secrets** | IAM Access Key with `s3:GetObject` on `cicd-poc-elizeu` |
| `AWS_SECRET_ACCESS_KEY` | **Secrets** | IAM Secret Key |
| `DB_PASSWORD` | **Secrets** | Password set in `terraform.tfvars` |
| `SMTP_PASSWORD` | **Secrets** | 16-char Google App Password or AWS SES SMTP password *(optional)* |
| `AWS_REGION` | **Variables** | `us-east-1` (or your deployed region) |
| `S3_BUCKET_NAME` | **Variables** | `cicd-poc-elizeu` |
| `DUMP_FILE_NAME` | **Variables** | `baseline_data.sql` |
| `DB_HOST` | **Variables** *(or Secrets)* | `terraform output -raw rds_address` |
| `DB_PORT` | **Variables** | `1521` |
| `DB_SERVICE_NAME` | **Variables** | `ORCL` |
| `DB_USER` | **Variables** | `dbadmin` |
| `NOTIFY_EMAIL` | **Variables** | `dba-email@example.com` *(optional)* |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` | **Variables** | Optional SMTP host (`smtp.gmail.com`), port (`587`), and sender user |

### 5. Trigger a Ticket Pull Request Demo
```bash
git checkout -b RITM00001
# Edit or add a SQL file in sql/migrations/
git add sql/migrations/RITM00001_sample_change.sql
git commit -m "RITM00001: Add order shipment tracking table and channel column"
git push -u origin RITM00001
```
Open a Pull Request on GitHub (or run `gh pr create --base main --head RITM00001 --fill`). Watch the **DBRE Oracle CI/CD** workflow lint the SQL, hydrate `RITM00001` on RDS Oracle from S3, execute the migration, and publish `test_lint_report.txt` as a downloadable build artifact.

### 6. Tear Down Infrastructure & Clean Up Ticket Branches After Demo
Switch back to `main`, delete both the remote and local ticket branches so future demos start fresh, and destroy the ephemeral AWS infrastructure:

```bash
# Switch to main and clean up remote + local ticket branches
git checkout main
git push -d origin RITM00001
git branch -D RITM00001

# Tear down ephemeral AWS resources (RDS, VPC, S3)
cd terraform
terraform destroy
```
*(Note: Use `git branch -d RITM00001` if the PR was merged into `main`, or `git branch -D RITM00001` if closing/discarding an unmerged demo branch.)*

---

## PROBLEMS & Troubleshooting

Below are common environment issues encountered when setting up a fresh GitHub Codespaces container and how to resolve them:

### 1. Git Commit GPG Signing Error (`403 | Author is invalid`)
**Error:**
```text
error: gpg failed to sign the data:
[GNUPG:] BEGIN_SIGNING
2026/12/04 11:43:47 error signing commit: error signing commit: error making request: 403 | Author is invalid, error making request: 403 | Author is invalid
```
**Solution:**
Disable automatic GPG commit signing in the local repository and align your Git author identity:
```bash
git config commit.gpgsign false
git config user.name "Elizeu Ferreira"
git config user.email "elizeu8911@gmail.com"
OR 
git config commit.gpgsign false (to disable gpg sign)
```

### 2. AWS CLI Not Installed in GitHub Codespaces (`aws --version`)
**Symptom:** Running `aws --version` returns `aws: command not found`.

**Solution (Install AWS CLI v2):**
```bash
curl -fsSL https://awscli.amazonaws.com/v2/install.sh | bash
```
*(Alternatively, using the official zip installer on Linux x86_64 if the install script requires `sudo`):*
```bash
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "/tmp/awscliv2.zip"
unzip -q /tmp/awscliv2.zip -d /tmp
sudo /tmp/aws/install
rm -rf /tmp/aws /tmp/awscliv2.zip
```

### 3. Terraform Not Installed in GitHub Codespaces (`terraform --version`)
**Symptom:** Running `terraform --version` returns `terraform: command not found`.

**Solution (Install HashiCorp Terraform via APT):**
```bash
sudo apt-get update && sudo apt-get install -y gnupg software-properties-common wget
wget -O- https://apt.releases.hashicorp.com/gpg | \
  gpg --dearmor | \
  sudo tee /usr/share/keyrings/hashicorp-archive-keyring.gpg > /dev/null
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | \
  sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt-get update && sudo apt-get install -y terraform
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
| **Network Security** | Publicly accessible ephemeral RDS endpoint (`1521`) for GitHub-hosted runners. | Private subnets only; **Self-Hosted Ephemeral GitHub Runners** on AWS EKS/ECS reaching Exadata Client Subnets over AWS Transit Gateway / VPC Lattice with TLS (`TCPS:2484`) and AWS Secrets Manager rotation. |
| **Observability & Post-Deploy SRE** | Pipeline log telemetry + `test_lint_report.txt` artifact & SMTP notifications. | **Oracle Enterprise Manager (OEM) 13c** (ASH/AWR, blocking session alerts, SQL performance analyzer) correlated with **Dash0** (OpenTelemetry traces, deployment markers, SLO burn-rate alerts). |