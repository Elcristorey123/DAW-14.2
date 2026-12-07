import time

START_TIME = time.time()
COUNTERS = {"requests_total": 0, "errors_4xx": 0, "errors_5xx": 0}


class MetricsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        COUNTERS["requests_total"] += 1
        if 400 <= response.status_code < 500:
            COUNTERS["errors_4xx"] += 1
        elif response.status_code >= 500:
            COUNTERS["errors_5xx"] += 1
        return response