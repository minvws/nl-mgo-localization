from time import perf_counter

from fastapi.routing import APIRoute
from mgo_metric_service import MetricsClient
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class HTTPMetricMiddleware:
    def __init__(self, app: ASGIApp, metrics_client: MetricsClient):
        self.app = app
        self.metrics_client = metrics_client

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        start = perf_counter()

        status_code: int = 0
        method = scope.get("method", "").lower()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # Route: only available after app has executed (depends on router implementation)
            route = scope.get("route")

            route_name = self._route_name(route, status_code)

            duration_ms = (perf_counter() - start) * 1000.0
            status_class = self._status_class(status_code)

            self.metrics_client.incr(
                "http.requests.total",
                tags=(
                    ("method", method),
                    ("route", route_name),
                    ("status_class", status_class),
                ),
            )

            self.metrics_client.timing(
                "http.request.duration_ms",
                duration_ms,
                tags=(
                    ("method", method),
                    ("route", route_name),
                    ("status_class", status_class),
                ),
            )

    def _route_name(self, route: object | None, status_code: int) -> str:
        if isinstance(route, APIRoute):
            return route.name
        if status_code == 404:
            return "404"
        return "unknown"

    def _status_class(self, status_code: int) -> str:
        if 200 <= status_code < 300:
            return "2xx"
        if 300 <= status_code < 400:
            return "3xx"
        if 400 <= status_code < 500:
            return "4xx"
        return "5xx"
