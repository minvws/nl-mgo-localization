import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient
from mgo_metric_service import FakeMetricsClient, MetricsClient
from pytest_mock import MockerFixture

from app.main import create_fastapi_app
from app.middleware import HTTPMetricMiddleware
from tests.utils import configure_bindings


class TestHTTPMetricMiddleware:
    TIMER_START = 10.0
    TIMER_END = 12.5
    TIMER_DURATION_MS = (TIMER_END - TIMER_START) * 1000.0

    @pytest.fixture(autouse=True)
    def patch_perf_counter(self, mocker: MockerFixture) -> None:
        mocker.patch(
            "app.middleware.http.perf_counter",
            side_effect=[self.TIMER_START, self.TIMER_END],
        )

    def test_middleware_is_registered_and_metrics_are_collected(self) -> None:
        metrics_client = FakeMetricsClient()
        configure_bindings(lambda binder: binder.bind(MetricsClient, metrics_client))

        app = create_fastapi_app()
        test_client = TestClient(app)

        response = test_client.get("/")
        assert response.status_code == 200
        assert metrics_client.call_count > 0

    def test_2xx_success(self) -> None:
        metrics_client = FakeMetricsClient()

        app = FastAPI()
        app.add_middleware(HTTPMetricMiddleware, metrics_client=metrics_client)

        @app.get("/")
        def homepage() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            return {"version": "v0.1.0"}

        test_client = TestClient(app)
        response = test_client.get("/")

        assert response.status_code == 200
        metrics_client.assert_incr(
            "http.requests.total|tags=[method=get,route=homepage,status_class=2xx]",
            count=1,
        )
        metrics_client.assert_timing(
            "http.request.duration_ms|tags=[method=get,route=homepage,status_class=2xx]",
            duration_ms=self.TIMER_DURATION_MS,
        )

    def test_3xx_redirect(self) -> None:
        metrics_client = FakeMetricsClient()

        app = FastAPI()
        app.add_middleware(HTTPMetricMiddleware, metrics_client=metrics_client)

        @app.get("/")
        def redirect() -> RedirectResponse:  # pyright: ignore[reportUnusedFunction]
            return RedirectResponse("/other")

        test_client = TestClient(app)
        response = test_client.get("/", follow_redirects=False)

        assert response.status_code == 307
        metrics_client.assert_incr(
            "http.requests.total|tags=[method=get,route=redirect,status_class=3xx]",
            count=1,
        )
        metrics_client.assert_timing(
            "http.request.duration_ms|tags=[method=get,route=redirect,status_class=3xx]",
            duration_ms=self.TIMER_DURATION_MS,
        )

    def test_404_without_matching_route_uses_404_as_route_name(self) -> None:
        metrics_client = FakeMetricsClient()

        app = FastAPI()
        app.add_middleware(HTTPMetricMiddleware, metrics_client=metrics_client)

        test_client = TestClient(app)
        response = test_client.get("/missing")

        assert response.status_code == 404
        metrics_client.assert_incr(
            "http.requests.total|tags=[method=get,route=404,status_class=4xx]",
            count=1,
        )
        metrics_client.assert_timing(
            "http.request.duration_ms|tags=[method=get,route=404,status_class=4xx]",
            duration_ms=self.TIMER_DURATION_MS,
        )

    def test_404_from_known_route_keeps_route_name(self) -> None:
        metrics_client = FakeMetricsClient()

        app = FastAPI()
        app.add_middleware(HTTPMetricMiddleware, metrics_client=metrics_client)

        @app.get("/items/{item_id}")
        def get_item(item_id: str) -> None:  # pyright: ignore[reportUnusedFunction]
            raise HTTPException(status_code=404)

        test_client = TestClient(app)
        response = test_client.get("/items/abc")

        assert response.status_code == 404
        metrics_client.assert_incr(
            "http.requests.total|tags=[method=get,route=get_item,status_class=4xx]",
            count=1,
        )
        metrics_client.assert_timing(
            "http.request.duration_ms|tags=[method=get,route=get_item,status_class=4xx]",
            duration_ms=self.TIMER_DURATION_MS,
        )

    def test_5xx_exception(self) -> None:
        metrics_client = FakeMetricsClient()

        app = FastAPI()
        app.add_middleware(HTTPMetricMiddleware, metrics_client=metrics_client)

        @app.get("/")
        def crash() -> None:  # pyright: ignore[reportUnusedFunction]
            raise RuntimeError("boom")

        test_client = TestClient(app)
        with pytest.raises(RuntimeError):
            test_client.get("/")

        metrics_client.assert_incr(
            "http.requests.total|tags=[method=get,route=crash,status_class=5xx]",
            count=1,
        )
        metrics_client.assert_timing(
            "http.request.duration_ms|tags=[method=get,route=crash,status_class=5xx]",
            duration_ms=self.TIMER_DURATION_MS,
        )

    @pytest.mark.asyncio
    async def test_non_http_scope_passthrough_without_metrics(self, mocker: MockerFixture) -> None:
        metrics_client = FakeMetricsClient()

        inner_app = mocker.AsyncMock()
        middleware = HTTPMetricMiddleware(inner_app, metrics_client=metrics_client)

        scope = {"type": "websocket"}
        receive = mocker.Mock()
        send = mocker.Mock()

        await middleware(scope, receive, send)

        inner_app.assert_awaited_once_with(scope, receive, send)
        metrics_client.assert_incr("http.requests.total", times=0)
