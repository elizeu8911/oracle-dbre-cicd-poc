#!/usr/bin/env python3
"""
send_report.py
Optional notification helper that emails test_lint_report.txt and PR SQL scripts
to the configured recipient via SMTP (TLS). Skips cleanly if SMTP credentials are not configured.
"""

import argparse
import os
import smtplib
import sys
from email.message import EmailMessage


def main() -> int:
    parser = argparse.ArgumentParser(description="Email DB CI/CD validation report and SQL files.")
    parser.add_argument("--report", default="test_lint_report.txt", help="Path to lint/test report")
    parser.add_argument("--branch", default="unknown", help="Ticket branch name")
    parser.add_argument("--status", default="COMPLETED", help="Overall pipeline status")
    parser.add_argument("sql_files", nargs="*", help="SQL files to attach")
    args = parser.parse_args()

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587") or "587")
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
    notify_email = os.environ.get("NOTIFY_EMAIL", "elizeu_sferreira@hotmail.com").strip()

    if not (smtp_host and smtp_user and smtp_password and notify_email):
        print("SMTP credentials not configured; skipping email notification (artifact still uploaded).")
        return 0

    report_body = "Report file not found."
    if os.path.isfile(args.report):
        with open(args.report, "r", encoding="utf-8") as f:
            report_body = f.read()

    msg = EmailMessage()
    msg["Subject"] = f"[DBRE CI/CD][{args.status}] Branch {args.branch} Validation Report"
    msg["From"] = smtp_user
    msg["To"] = notify_email
    msg.set_content(
        f"DBRE Oracle CI/CD Pipeline completed with status: {args.status}\n"
        f"Ticket Branch: {args.branch}\n\n"
        f"{report_body}"
    )

    attachments = [args.report] + list(args.sql_files)
    for filepath in attachments:
        if filepath and os.path.isfile(filepath):
            with open(filepath, "rb") as f:
                data = f.read()
            msg.add_attachment(
                data,
                maintype="text",
                subtype="plain",
                filename=os.path.basename(filepath),
            )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)

    print(f"Sent DB CI/CD report email to {notify_email}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())