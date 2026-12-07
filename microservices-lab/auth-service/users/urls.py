from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.login, name="login"),
    path("validate/", views.validate_token, name="validate-token"),
    path("health/", views.health, name="health"),
    path("metrics/", views.metrics, name="metrics"),
]