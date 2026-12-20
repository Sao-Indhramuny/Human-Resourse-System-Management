from functools import wraps
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from .models import AuditLog


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("/login/")
            emp = getattr(request.user, "employee", None)
            if emp is None or emp.role not in roles:
                AuditLog.objects.create(
                    actor_email=request.user.email, action="ACCESS_DENIED",
                    detail=f"{request.path} requires {roles}",
                    ip_address=request.META.get("REMOTE_ADDR"))
                return HttpResponseForbidden("You do not have permission to view this page.")
            return view(request, *args, **kwargs)
        return wrapper
    return decorator