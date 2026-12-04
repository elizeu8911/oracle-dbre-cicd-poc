#!/usr/bin/env python3
"""
send_report.py
Optional notification helper that emails test_lint_report.txt and PR SQL scripts
to the configured recipient via SMTP (STARTTLS 587 or SSL 465).
Never fails the CI/CD pipeline if optional SMTP delivery encounters an error.
"""

import argparse
import os
import smtplib
import ssl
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
    raw_port = os.environ.get("SMTP_PORT", "").strip()
    smtp_port = int(raw_port) if raw_port.isdigit() else 587
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
    notify_email = os.environ.get("NOTIFY_EMAIL", "elizeu_sferreira@hotmail.com").strip()

    # Google App Passwords are often copied as 'xxxx xxxx xxxx xxxx' — strip internal spaces
    if "gmail.com" in smtp_host.lower():
        smtp_password = smtp_password.replace(" ", "")

    if not (smtp_host and smtp_user and smtp_password and notify_email):
        print("SMTP credentials not fully configured; skipping optional email (artifact already uploaded).")
        return 0

    # Support AWS SES (where SMTP_USER is an IAM key ID) and Gmail/SMTP (where SMTP_USER is an email)
    smtp_from = os.environ.get("SMTP_FROM", "").strip()
    if not smtp_from:
        smtp_from = smtp_user if "@" in smtp_user else notify_email

    report_body = "Report file not found."
    if os.path.isfile(args.report):
        with open(args.report, "r", encoding="utf-8") as f:
            report_body = f.read()

    msg = EmailMessage()
    msg["Subject"] = f"[DBRE CI/CD][{args.status}] Branch {args.branch} Validation Report"
    msg["From"] = smtp_from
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

    try:
        context = ssl.create_default_context()
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20, context=context) as server:
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)

        print(f"Successfully sent DB CI/CD report email with attachments to {notify_email}.")
    except Exception as exc:
        # Emit a visible GitHub Actions warning without turning a green DB test run red
        print(
            f"::warning::Optional SMTP email delivery failed ({type(exc).__name__}: {exc}). "
            f"Check SMTP_USER / 16-char Google App Password (or AWS SES SMTP credentials). "
            f"SQL & test_lint_report.txt are still available in GitHub Actions Artifacts."
        )
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())