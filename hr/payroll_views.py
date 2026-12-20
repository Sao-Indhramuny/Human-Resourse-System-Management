import calendar
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMessage
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST
from xhtml2pdf import pisa

from accounts.decorators import role_required
from accounts.models import AuditLog
from .forms import PayrollConfigForm
from .models import Employee, Payslip, PayrollRun
from .payroll_utils import get_config, calculate_payslip, D


def _audit(request, action, detail=""):
    AuditLog.objects.create(actor_email=request.user.email, action=action, detail=detail,
                            ip_address=request.META.get("REMOTE_ADDR"))


@role_required("ADMIN")
def payroll_list(request):
    today = timezone.localdate()
    prev_month = today.month - 1 or 12
    prev_year = today.year if today.month > 1 else today.year - 1

    if request.method == "POST":
        try:
            month, year = int(request.POST["month"]), int(request.POST["year"])
            if not 1 <= month <= 12:
                raise ValueError
        except (KeyError, ValueError):
            messages.error(request, "Choose a valid month and year.")
            return redirect("/payroll/")

        if PayrollRun.objects.filter(month=month, year=year).exists():
            messages.error(request, "A payroll run for that month already exists. Delete it first to regenerate.")
            return redirect("/payroll/")

        cfg = get_config()
        last_day = date(year, month, calendar.monthrange(year, month)[1])
        staff = Employee.objects.filter(is_active=True, hire_date__lte=last_day).exclude(
            employment_status="TERMINATED")
        with transaction.atomic():
            run = PayrollRun.objects.create(month=month, year=year, config=cfg,
                                            created_by=request.user.employee)
            for emp in staff:
                Payslip.objects.create(payroll_run=run, employee=emp,
                                       **calculate_payslip(emp, year, month, cfg))
        _audit(request, "PAYROLL_RUN_CREATED", f"{year}-{month:02d}, {staff.count()} payslips")
        messages.success(request, f"Payroll generated for {staff.count()} employees.")
        return redirect(f"/payroll/{run.pk}/")

    return render(request, "payroll_list.html", {
        "runs": PayrollRun.objects.select_related("config").order_by("-year", "-month"),
        "months": [(i, calendar.month_name[i]) for i in range(1, 13)],
        "sel_month": prev_month, "sel_year": prev_year,
    })


@role_required("ADMIN")
def payroll_detail(request, pk):
    run = get_object_or_404(PayrollRun.objects.select_related("config"), pk=pk)
    slips = run.payslips.select_related("employee").order_by("employee__employee_code")
    total = sum((p.net_pay for p in slips), Decimal(0))
    return render(request, "payroll_detail.html", {"run": run, "slips": slips, "total": total})


@role_required("ADMIN")
@require_POST
def payroll_delete(request, pk):
    run = get_object_or_404(PayrollRun, pk=pk)
    _audit(request, "PAYROLL_RUN_DELETED", f"{run.year}-{run.month:02d}")
    run.delete()
    messages.success(request, "Payroll run deleted.")
    return redirect("/payroll/")


@role_required("ADMIN")
def payroll_config(request):
    cfg = get_config()
    form = PayrollConfigForm(request.POST or None, instance=cfg)
    if request.method == "POST" and form.is_valid():
        form.save()
        _audit(request, "PAYROLL_CONFIG_CHANGED", cfg.name)
        messages.success(request, "Payroll rules updated. They apply to new payroll runs.")
        return redirect("/payroll/")
    return render(request, "form.html", {"form": form, "title": "Payroll rules (configurable)", "back": "/payroll/"})


@login_required
def my_payslips(request):
    slips = Payslip.objects.filter(employee=request.user.employee).select_related(
        "payroll_run").order_by("-payroll_run__year", "-payroll_run__month")
    return render(request, "my_payslips.html", {"slips": slips})


# ---------- PDF + email ----------
def _own_or_admin(request, pk):
    ps = get_object_or_404(
        Payslip.objects.select_related("employee", "employee__department", "employee__position",
                                       "payroll_run", "payroll_run__config"), pk=pk)
    me = request.user.employee
    if me.role != "ADMIN" and ps.employee_id != me.pk:
        _audit(request, "ACCESS_DENIED", f"Tried to open payslip #{pk}")
        return None
    return ps


def _pdf_bytes(ps):
    cfg = ps.payroll_run.config
    html = render_to_string("payslip_pdf.html", {
        "ps": ps, "cfg": cfg,
        "period": date(ps.payroll_run.year, ps.payroll_run.month, 1),
        "ss_pct": (D(cfg.social_security_rate) * 100).normalize(),
        "tax_pct": (D(cfg.tax_rate) * 100).normalize(),
    })
    buf = BytesIO()
    result = pisa.CreatePDF(html, dest=buf)
    return None if result.err else buf.getvalue()


@login_required
def payslip_pdf(request, pk):
    ps = _own_or_admin(request, pk)
    if ps is None:
        return HttpResponseForbidden("You cannot view this payslip.")
    pdf = _pdf_bytes(ps)
    if pdf is None:
        return HttpResponse("Could not generate the PDF.", status=500)
    name = f"payslip_{ps.employee.employee_code}_{ps.payroll_run.year}-{ps.payroll_run.month:02d}.pdf"
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="{name}"'
    return resp


@role_required("ADMIN")
@require_POST
def payslip_email(request, pk):
    ps = _own_or_admin(request, pk)
    pdf = _pdf_bytes(ps)
    if pdf is None:
        messages.error(request, "Could not generate the PDF.")
        return redirect(f"/payroll/{ps.payroll_run_id}/")
    period = f"{ps.payroll_run.year}-{ps.payroll_run.month:02d}"
    mail = EmailMessage(
        subject=f"Your payslip for {period}",
        body=f"Hello {ps.employee.full_name},\n\nYour payslip for {period} is attached.\n\nHR Department",
        to=[ps.employee.email])
    mail.attach(f"payslip_{period}.pdf", pdf, "application/pdf")
    try:
        mail.send()
        _audit(request, "PAYSLIP_EMAILED", f"{ps.employee.email} {period}")
        messages.success(request, f"Payslip emailed to {ps.employee.email}.")
    except Exception as e:
        messages.error(request, f"Email failed: {e}")
    return redirect(f"/payroll/{ps.payroll_run_id}/")