from unittest.mock import patch

import httpx
import pytest
from pydantic import ValidationError

from cekrir.config import Settings
from cekrir.services.binderbyte import BinderByteUnavailable
from cekrir.services.tracking import (
    BinderByteTrackingProvider,
    HttpTrackingProvider,
    TrackingUnavailable,
    build_tracking_provider,
)


def test_binderbyte_is_default_and_maps_real_tracking_data():
    settings = Settings(_env_file=None, binderbyte_api_key="test-key")
    provider = build_tracking_provider(settings)
    assert isinstance(provider, BinderByteTrackingProvider)
    data = {
        "summary": {"status": "ON PROCESS"},
        "history": [
            {"date": "2026-12-01 10:00:00", "desc": "At sorting hub", "location": "Jakarta"},
            {"date": "invalid", "desc": "Invalid date"},
        ],
    }
    with patch("cekrir.services.tracking.binderbyte.check_tracking", return_value=data) as lookup:
        snapshot = provider.lookup("SPX12345", "spx")
    assert snapshot.status == "in_transit"
    assert snapshot.summary == "ON PROCESS"
    assert len(snapshot.history) == 1
    assert snapshot.history[0].description == "At sorting hub"
    assert lookup.call_args.args[1].resi_number == "SPX12345"
    assert lookup.call_args.args[1].courier == "spx"


@pytest.mark.parametrize("status,expected", [
    ("DELIVERED", "delivered"), ("PENDING", "pending"), ("RETURNED", "exception"),
])
def test_binderbyte_status_mapping(status, expected):
    provider = BinderByteTrackingProvider(Settings(_env_file=None))
    with patch("cekrir.services.tracking.binderbyte.check_tracking", return_value={
        "summary": {"status": status}, "history": [],
    }):
        assert provider.lookup("SPX12345", "spx").status == expected


def test_binderbyte_errors_and_unknown_status_are_sanitized():
    provider = BinderByteTrackingProvider(Settings(_env_file=None))
    with patch("cekrir.services.tracking.binderbyte.check_tracking", side_effect=BinderByteUnavailable("secret")):
        with pytest.raises(TrackingUnavailable, match="temporarily unavailable"):
            provider.lookup("SPX12345", "spx")
    with patch("cekrir.services.tracking.binderbyte.check_tracking", return_value={
        "summary": {"status": "unknown"}, "history": [],
    }):
        with pytest.raises(TrackingUnavailable, match="temporarily unavailable"):
            provider.lookup("SPX12345", "spx")


def test_http_provider_uses_configured_gateway_and_normalizes_response():
    provider = HttpTrackingProvider(
        Settings(
            _env_file=None,
            tracking_provider="http",
            tracking_api_url="https://tracking.example/track",
            tracking_api_key="secret",
        )
    )
    response = httpx.Response(
        200,
        json={"status": "delivered", "summary": "Delivered to recipient", "history": []},
        request=httpx.Request("POST", "https://tracking.example/track"),
    )
    with patch("cekrir.services.tracking.httpx.post", return_value=response) as post:
        assert provider.lookup("AB12345", "jne").status == "delivered"
        assert post.call_args.kwargs["json"] == {"resi_number": "AB12345", "courier": "jne"}
        assert post.call_args.kwargs["headers"] == {"Authorization": "Bearer secret"}
        assert post.call_args.kwargs["follow_redirects"] is False


@pytest.mark.parametrize("status,body", [(429, {}), (200, {"status": "unknown"}), (500, {})])
def test_http_failures_are_sanitized(status, body):
    settings = Settings(_env_file=None, tracking_provider="http", tracking_api_url="https://x.test")
    response = httpx.Response(
        status, json=body, request=httpx.Request("POST", "https://x.test?key=secret")
    )
    with patch("cekrir.services.tracking.httpx.post", return_value=response):
        with pytest.raises(TrackingUnavailable, match="temporarily unavailable"):
            HttpTrackingProvider(settings).lookup("AB12345", "jne")


def test_http_provider_requires_url():
    with pytest.raises(ValidationError, match="CEKRIR_TRACKING_API_URL"):
        Settings(_env_file=None, tracking_provider="http")
