from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.login_page, name="login"),
    path("auth/firebase-login/", views.firebase_login, name="firebase_login"),
    path("logout/", views.logout_view, name="logout"),
]