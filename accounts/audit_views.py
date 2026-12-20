from datetime import date

from django.core.paginator import Paginator
from django.shortcuts import render

from .decorators import role_required
from .models import AuditLog


@role_required("ADMIN")
def audit_list(request):
    qs = AuditLog.objects.all()
    action = request.GET.get("action", "")
    q = request.GET.get("q", "").strip()
    day = request.GET.get("date", "")

    if action:
        qs = qs.filter(action=action)
    if q:
        qs = qs.filter(actor_email__icontains=q)
    if day:
        try:
            qs = qs.filter(created_at__date=date.fromisoformat(day))
        except ValueError:
            pass

    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)

    return render(request, "audit_list.html", {
        "page": page,
        "actions": AuditLog.objects.order_by().values_list("action", flat=True).distinct().order_by("action"),
        "sel_action": action, "q": q, "day": day,
        "querystring": params.urlencode(),
        "denied_count": AuditLog.objects.filter(action__in=["ACCESS_DENIED", "LOGIN_DENIED"]).count(),
    })