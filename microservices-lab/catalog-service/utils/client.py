import logging
import os
import uuid

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000")
DEFAULT_TIMEOUT = int(os.getenv("AUTH_SERVICE_TIMEOUT", "3"))


def _build_session():
    session = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


_session = _build_session()


def call_auth_service(endpoint: str, headers: dict = None, method: str = "GET", json_body=None):
    """
    Llama a auth-service con retries + timeout + X-Request-ID.
    Devuelve dict: {"ok": bool, "status": int, "data": ..., "error": ...}
    """
    url = AUTH_SERVICE_URL.rstrip("/") + "/" + endpoint.lstrip("/")
    hdrs = dict(headers or {})
    hdrs.setdefault("X-Request-ID", uuid.uuid4().hex)
    try:
        resp = _session.request(
            method=method,
            url=url,
            headers=hdrs,
            json=json_body,
            timeout=DEFAULT_TIMEOUT,
        )
        try:
            data = resp.json()
        except ValueError:
            data = resp.text
        return {
            "ok": 200 <= resp.status_code < 300,
            "status": resp.status_code,
            "data": data,
            "request_id": hdrs["X-Request-ID"],
        }
    except requests.RequestException as e:
        logger.error("auth-service call failed url=%s error=%s", url, e)
        return {
            "ok": False,
            "status": 503,
            "data": {"error": str(e)},
            "request_id": hdrs.get("X-Request-ID"),
        }