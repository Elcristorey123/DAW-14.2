from django.contrib import admin
from django.urls import path, include

from users import views as users_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", users_views.health, name="health-root"),
    path("metrics/", users_views.metrics, name="metrics-root"),
    path("api/", include("users.urls")),
]