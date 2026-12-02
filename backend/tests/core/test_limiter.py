"""Unit tests for app.core.limiter."""

from types import SimpleNamespace

from app.core.limiter import _rate_limit_key


def test_rate_limit_key_priority():
    req_user = SimpleNamespace(
        state=SimpleNamespace(user_id="user-123"),
        headers={"X-Forwarded-For": "1.2.3.4"},
        client=SimpleNamespace(host="5.6.7.8"),
    )
    assert _rate_limit_key(req_user) == "user:user-123"

    req_forwarded = SimpleNamespace(
        state=SimpleNamespace(),
        headers={"X-Forwarded-For": "10.0.0.1, 10.0.0.2"},
        client=SimpleNamespace(host="5.6.7.8"),
    )
    assert _rate_limit_key(req_forwarded) == "ip:10.0.0.1"

    req_direct = SimpleNamespace(
        state=SimpleNamespace(),
        headers={},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert _rate_limit_key(req_direct) == "ip:127.0.0.1"

    req_unknown = SimpleNamespace(state=SimpleNamespace(), headers={}, client=None)
    assert _rate_limit_key(req_unknown) == "ip:unknown"
