# HR Management System (HRMS)

A role-based HR web app built with Django, SQL Server, and Firebase (Gmail login).

## Features

- **Gmail login** with Firebase. Only emails registered by HR can sign in.
- **Roles:** Admin/HR, Manager, Employee, with permission checks on every page.
- **Employees, departments, positions** management with employment status.
- **Leave:** request, approve/reject workflow, per-year balances, overlap and balance checks.
- **Attendance:** check-in/check-out, late detection, working hours, monthly summary, team view.
- **Payroll:** configurable sample rules, step-by-step traceable calculations, payslip PDFs, email delivery.
- **Audit trail:** every login, denial, leave decision and payroll action is logged. Admins can browse it with filters (action, user, date) and one-click views of authorization failures and denied logins. The log is read-only, even in `/admin/`.
- **Modern interface:** left sidebar navigation (slide-out menu on phones), night mode that remembers your choice, logout confirmation, and "Show more" on long lists.

## Tech stack

Django 6.1, SQL Server (mssql-django), Firebase Authentication (firebase-admin), Bootstrap 5, xhtml2pdf.

## Setup

### Prerequisites

- Python 3.12 or newer (the project was built on Django 6.1)
- SQL Server Express and **ODBC Driver 18 for SQL Server**
- A Firebase project with the **Google** sign-in provider enabled
- (Optional) A Gmail account with a Google App password, for sending payslip emails

### Steps

1. **Create a virtual environment and install packages**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install django mssql-django pyodbc firebase-admin xhtml2pdf python-dotenv
   ```

2. **Create the database** in SSMS:



## Project timeline

| Phase | Work | Dates | Status |
|---|---|---|---|
| 1. Planning and setup | Read the brief (HR Management System), choose Django + SQL Server + Firebase, create the project, connect to SQL Server (`HRMS_DB`) | ~17-18 Dec 2026 | Done |
| 2. Data model | Department, Position, Employee, LeaveBalance, LeaveRequest, Attendance, PayrollConfig, PayrollRun, Payslip, AuditLog; migrations and superuser | ~18 Dec | Done |
| 3. Authentication | Firebase Gmail login, registered-email check, roles, permission decorator, login audit | ~18-19 Dec | Done |
| 4. Core HR screens | Employee, department and position management (add, edit, delete, search) | ~19 Dec | Done |
| 5. Leave workflow | Requests, overlap and balance checks, manager/admin approval, balances, notifications of status | ~19 Dec | Done |
| 6. Attendance | Check-in/out, late detection, working hours, monthly and team summaries, leave days shown | ~19 Dec | Done |
| 7. Payroll | Configurable rules, traceable calculations, payslip PDFs, email delivery (first payslip email 20 Dec) | 19-20 Dec | Done |
| 8. Audit trail | Audit page with filters, authorization failure views, read-only log | 20 Dec | Done |
| 9. Interface polish | Left sidebar, night mode, logout confirmation, "Show more" on lists | 20 Dec | Done |
| 10. Demo data and docs | `seed_demo` command, README, demo script | 20 Dec | Done |
| 11. Final polish | Dark login page, remove the extra "Basic" payroll column, rehearse the demo script with three sessions | 21 Dec (suggested) | To do |
| 12. Submission and demo | Final check of `.gitignore` and secrets, delete `smtp_test.py`, present to the lecturer | 22-23 Dec (set your real date) | To do |

### Skipped deliverables (agreed)

HR workflow diagram, permission matrix document, payroll calculation examples, PDF reports and automated tests.

### Milestones

1. **Login works end to end** (19 Dec)
2. **Leave and attendance flows working** (19 Dec)
3. **First payroll run and payslip PDF** (19 Dec)
4. **First real payslip email** (20 Dec)
5. **Audit trail and authorization failure demo ready** (20 Dec)