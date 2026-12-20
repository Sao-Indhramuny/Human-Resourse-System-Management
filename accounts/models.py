from django.db import models


class AuditLog(models.Model):
    actor_email = models.CharField(max_length=254, blank=True)
    action = models.CharField(max_length=100)      # e.g. LOGIN_SUCCESS, LOGIN_DENIED, ACCESS_DENIED
    detail = models.CharField(max_length=500, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]