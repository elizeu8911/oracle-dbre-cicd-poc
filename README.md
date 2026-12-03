# Oracle DBRE CI/CD Guardrails & Ephemeral Schema Testing POC

**Database Reliability Engineering (DBRE)** Proof of Concept built on **GitHub Actions**, **Terraform**, **AWS S3**, and **Amazon RDS for Oracle (SE2 License Included)**.

Every Pull Request from a ticket branch (`RITM*` / `CHG*`) automatically runs two gates before a DBA or peer merges database changes:
1. **Static SQL Standards & DBRE Risk Guardrails (`scripts/validate_sql.py`)**: Enforces naming conventions (`<= 30` chars, column domain suffixes), safe online DDL (`NOT NULL` with `DEFAULT`, `NOVALIDATE` constraint checks), and blocks destructive DDL/unbounded DML.
2. **Isolated Schema Verification on RDS Oracle (`scripts/run_oracle_test.py`)**: Connects via `python-oracledb` in **Thin Mode** (zero Oracle Instant Client dependency), creates an isolated uppercase schema named after the ticket (`RITM00001`), hydrates a fresh baseline schema from S3, and executes the PR's SQL scripts transactionally.

---

## Repository Structure

```text
├── .github/workflows/
│   └── db-cicd.yml                      # GitHub Actions PR & manual demo pipeline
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