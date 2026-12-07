import logging
import os
import uuid

import jwt
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class JWTAuthMiddleware(MiddlewareMixin):
    """
    Valida JWT en el header Authorization: Bearer <token>.
    Excluye /health/, /metrics/ y /admin/.
    Propaga/genera X-Request-ID y lo deja en request.request_id.
    """

    EXEMPT_PATHS = ("/health/", "/metrics/")
    EXEMPT_PREFIXES = ("/admin/",)

    def process_request(self, request):
        # X-Request-ID: leer o generar
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.request_id = request_id

        # Exenciones
        if request.path in self.EXEMPT_PATHS or request.path.startswith(self.EXEMPT_PREFIXES):
            return None

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            logger.warning("401 token missing path=%s request_id=%s", request.path, request_id)
            return JsonResponse(
                {"error": "Token missing", "request_id": request_id}, status=401
            )

        token = auth_header.split(" ", 1)[1]
        jwt_secret = os.getenv("JWT_SECRET", "dev-secret-change-in-prod")
        try:
            payload = jwt.decode(token, jwt_secret, algorithms=["HS256"])
            request.user_id = payload.get("user_id")
            request.jwt_payload = payload
        except jwt.ExpiredSignatureError:
            logger.warning("401 token expired request_id=%s", request_id)
            return JsonResponse(
                {"error": "Token expired", "request_id": request_id}, status=401
            )
        except jwt.InvalidTokenError as e:
            logger.warning("403 invalid token request_id=%s error=%s", request_id, e)
            return JsonResponse(
                {"error": f"Invalid token: {e}", "request_id": request_id}, status=403
            )
        return None