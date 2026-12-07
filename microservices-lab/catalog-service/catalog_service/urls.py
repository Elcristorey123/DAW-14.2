from django.contrib import admin
from django.urls import path, include

from products import views as products_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", products_views.health, name="health-root"),
    path("metrics/", products_views.metrics, name="metrics-root"),
    path("api/", include("products.urls")),
]