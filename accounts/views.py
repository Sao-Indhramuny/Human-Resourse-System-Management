import json
import time

import firebase_admin
from firebase_admin import credentials, auth as fb_auth
from django.conf import settings
from django.contrib.auth import login, logout, get_user_model
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from hr.models import Employee
from .models import AuditLog

if not firebase_admin._apps:
    firebase_admin.initialize_app(credentials.Certificate(str(settings.FIREBASE_KEY_PATH)))


def client_ip(request):
    return request.META.get("REMOTE_ADDR")


def safe_next(request, value):
    """Only allow redirects back to this site."""
    if value and url_has_allowed_host_and_scheme(
            value, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return value
    return "/dashboard/"


def rate_limited(request):
    key = f"login-attempts:{client_ip(request)}"
    attempts = cache.get(key, 0) + 1
    cache.set(key, attempts, settings.LOGIN_RATE_WINDOW)
    return attempts > settings.LOGIN_RATE_LIMIT


def deny(request, email, reason, message, status=403):
    AuditLog.objects.create(actor_email=email, action="LOGIN_DENIED", detail=reason,
                            ip_address=client_ip(request))
    return JsonResponse({"error": message}, status=status)


@never_cache
def login_page(request):
    nxt = safe_next(request, request.GET.get("next"))
    if request.user.is_authenticated and hasattr(request.user, "employee"):
        return redirect(nxt)
    return render(request, "login.html", {
        "firebase_config": json.dumps(settings.FIREBASE_WEB_CONFIG),
        "next": nxt,
    })


@require_POST
def firebase_login(request):
    if rate_limited(request):
        AuditLog.objects.create(action="LOGIN_RATE_LIMITED", ip_address=client_ip(request))
        return JsonResponse({"error": "Too many attempts. Please wait a few minutes."}, status=429)

    try:
        body = json.loads(request.body)
        decoded = fb_auth.verify_id_token(body["idToken"], check_revoked=True, clock_skew_seconds=10)
    except Exception:
        return deny(request, "", "Invalid or revoked token", "Sign in failed. Please try again.", 401)

    email = (decoded.get("email") or "").lower()

    if decoded.get("firebase", {}).get("sign_in_provider") != "google.com":
        return deny(request, email, "Wrong provider", "Please sign in with Google.")

    if time.time() - decoded.get("auth_time", 0) > 300:
        return deny(request, email, "Stale sign-in", "Your sign-in expired. Please try again.", 401)

    if not decoded.get("email_verified"):
        return deny(request, email, "Email not verified", "Your Google email is not verified.")

    domain = settings.ALLOWED_EMAIL_DOMAIN
    if domain and not email.endswith("@" + domain.lower()):
        return deny(request, email, "Domain not allowed", f"Only @{domain} accounts can sign in.")

    try:
        employee = Employee.objects.get(email__iexact=email, is_active=True)
    except Employee.DoesNotExist:
        return deny(request, email, "Not registered by HR",
                    "This Google account is not registered. Contact your HR administrator.")

    if employee.employment_status == "TERMINATED":
        return deny(request, email, "Terminated employee", "This account has been deactivated.")

    User = get_user_model()
    user = employee.user
    if user is None:
        user, _ = User.objects.get_or_create(username=email, defaults={"email": email})
        employee.user = user
    employee.firebase_uid = decoded["uid"]
    employee.save()

    request.session.flush()          # new session on login (prevents session fixation)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    cache.delete(f"login-attempts:{client_ip(request)}")
    AuditLog.objects.create(actor_email=email, action="LOGIN_SUCCESS", ip_address=client_ip(request))

    return JsonResponse({"ok": True, "redirect": safe_next(request, body.get("next"))})


@require_POST
def logout_view(request):
    email = request.user.email if request.user.is_authenticated else ""
    logout(request)
    AuditLog.objects.create(actor_email=email, action="LOGOUT", ip_address=client_ip(request))
    return redirect("/login/")