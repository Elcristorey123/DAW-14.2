import datetime
import logging
import os
import socket
import time
import uuid

import jwt
import psycopg
from django.conf import settings
from django.contrib.auth import authenticate
from django.db import connection
from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from auth_service.metrics import COUNTERS, START_TIME

logger = logging.getLogger(__name__)


def _request_id(request):
    """Devuelve el X-Request-ID entrante o genera uno nuevo."""
    return request.headers.get("X-Request-ID") or uuid.uuid4().hex


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    """
    POST /api/login/
    Body: {"username": "...", "password": "..."}
    Respuesta: {"token": "...", "expires_in": 3600, "token_type": "Bearer", "request_id": "..."}
    """
    request_id = _request_id(request)
    username = request.data.get("username")
    password = request.data.get("password")

    if not username or not password:
        return Response(
            {"error": "username y password son requeridos", "request_id": request_id},
            status=400,
        )

    user = authenticate(request, username=username, password=password)
    if user is None or not user.is_active:
        logger.warning("Login fallido para username=%s request_id=%s", username, request_id)
        return Response(
            {"error": "Credenciales inválidas", "request_id": request_id},
            status=401,
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    exp = now + datetime.timedelta(hours=settings.JWT_EXPIRATION_HOURS)
    payload = {
        "user_id": user.id,
        "username": user.username,
        "scope": "catalog:read catalog:write",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    logger.info("Login OK username=%s user_id=%s request_id=%s", user.username, user.id, request_id)
    return Response(
        {
            "token": token,
            "token_type": "Bearer",
            "expires_in": settings.JWT_EXPIRATION_HOURS * 3600,
            "request_id": request_id,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def validate_token(request):
    """
    GET /api/validate/
    Header: Authorization: Bearer <token>
    Respuesta: {"valid": true, "user_id": ..., "scope": ...}
    """
    request_id = _request_id(request)
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return Response(
            {"valid": False, "error": "Token missing", "request_id": request_id},
            status=401,
        )
    token = auth_header.split(" ", 1)[1]
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        return Response(
            {
                "valid": True,
                "user_id": payload.get("user_id"),
                "username": payload.get("username"),
                "scope": payload.get("scope"),
                "request_id": request_id,
            }
        )
    except jwt.ExpiredSignatureError:
        return Response(
            {"valid": False, "error": "Token expired", "request_id": request_id},
            status=401,
        )
    except jwt.InvalidTokenError as e:
        return Response(
            {"valid": False, "error": f"Invalid token: {e}", "request_id": request_id},
            status=403,
        )


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    """
    GET /health/
    Verifica conexión a la DB. Devuelve 200 si OK, 503 si falla.
    """
    request_id = _request_id(request)
    db_status = "connected"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as e:
        db_status = f"error: {e}"
        logger.error("Health DB check failed request_id=%s error=%s", request_id, e)
        return Response(
            {
                "status": "unhealthy",
                "service": "auth-service",
                "db": db_status,
                "request_id": request_id,
            },
            status=503,
        )

    return Response(
        {
            "status": "healthy",
            "service": "auth-service",
            "db": db_status,
            "request_id": request_id,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def metrics(request):
    """
    GET /metrics/
    Métricas básicas por proceso: peticiones totales, errores 4xx/5xx,
    uptime y el pod/worker que respondió (útil para ver el balanceo al escalar).
    En producción se usaría django-prometheus + Prometheus para agregarlas.
    """
    return JsonResponse(
        {
            "service": "auth-service",
            "pod": socket.gethostname(),
            "worker_pid": os.getpid(),
            "uptime_seconds": round(time.time() - START_TIME),
            **COUNTERS,
        }
    )
