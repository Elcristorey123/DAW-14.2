import logging
import os

from django.db import connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from utils.client import call_auth_service

logger = logging.getLogger(__name__)


def _req_id(request):
    return getattr(request, "request_id", None) or request.headers.get("X-Request-ID", "")


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    """
    GET /health/
    Verifica DB propia + dependencia auth-service.
    """
    request_id = _req_id(request)
    # 1) DB propia
    db_status = "connected"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as e:
        db_status = f"error: {e}"
        logger.error("catalog health DB failed request_id=%s error=%s", request_id, e)
        return Response(
            {"status": "unhealthy", "service": "catalog-service", "db": db_status,
             "request_id": request_id},
            status=503,
        )

    # 2) Dependencia auth-service
    auth_check = call_auth_service(
        "/health/", headers={"X-Request-ID": request_id or ""}, method="GET"
    )
    auth_status = "ok" if auth_check["ok"] else f"down (status={auth_check['status']})"

    overall = "healthy" if auth_check["ok"] else "degraded"
    http_status = 200 if auth_check["ok"] else 503

    return Response(
        {
            "status": overall,
            "service": "catalog-service",
            "db": db_status,
            "dependencies": {"auth-service": auth_status},
            "request_id": request_id,
        },
        status=http_status,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def metrics(request):
    return Response(
        {
            "service": "catalog-service",
            "note": "Métricas básicas; integrar django-prometheus para producción",
        }
    )


@api_view(["GET", "POST"])
def products_list(request):
    """
    GET  /api/products/  -> lista
    POST /api/products/  -> crea
    Requiere JWT (el middleware ya validó).
    """
    from .models import Product

    request_id = _req_id(request)

    if request.method == "GET":
        items = list(Product.objects.filter(is_active=True).values())
        return Response({"count": len(items), "results": items, "request_id": request_id})

    # POST
    data = request.data
    try:
        product = Product.objects.create(
            name=data["name"],
            description=data.get("description", ""),
            price=data["price"],
            stock=int(data.get("stock", 0)),
        )
    except KeyError as e:
        return Response(
            {"error": f"Campo requerido: {e}", "request_id": request_id}, status=400
        )
    except Exception as e:
        return Response({"error": str(e), "request_id": request_id}, status=400)

    return Response(
        {
            "id": product.id,
            "name": product.name,
            "price": str(product.price),
            "stock": product.stock,
            "request_id": request_id,
        },
        status=201,
    )


@api_view(["GET", "PUT", "DELETE"])
def product_detail(request, pk: int):
    from .models import Product

    request_id = _req_id(request)
    try:
        product = Product.objects.get(pk=pk)
    except Product.DoesNotExist:
        return Response(
            {"error": "Product not found", "request_id": request_id}, status=404
        )

    if request.method == "GET":
        return Response(
            {
                "id": product.id,
                "name": product.name,
                "description": product.description,
                "price": str(product.price),
                "stock": product.stock,
                "is_active": product.is_active,
                "request_id": request_id,
            }
        )

    if request.method == "PUT":
        data = request.data
        product.name = data.get("name", product.name)
        product.description = data.get("description", product.description)
        if "price" in data:
            product.price = data["price"]
        if "stock" in data:
            product.stock = int(data["stock"])
        if "is_active" in data:
            product.is_active = bool(data["is_active"])
        product.save()
        return Response({"status": "updated", "id": product.id, "request_id": request_id})

    # DELETE
    product.is_active = False
    product.save()
    return Response({"status": "deleted", "id": product.id, "request_id": request_id}, status=200)


@api_view(["GET"])
def whoami(request):
    """
    GET /api/whoami/ — devuelve el user_id del JWT validado.
    """
    return Response(
        {
            "user_id": getattr(request, "user_id", None),
            "payload": getattr(request, "jwt_payload", {}),
            "request_id": _req_id(request),
        }
    )