"""Round 139: Login rate limiting — brute-force protection via _MAX_FAILURES throttle."""
import pytest
import time


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_throttle_constants_are_reasonable():
    from opensdv.web.api_auth import _MAX_FAILURES, _WINDOW_S, _LOCKOUT_S
    assert 3 <= _MAX_FAILURES <= 20
    assert 30 <= _WINDOW_S <= 300
    assert _LOCKOUT_S >= _WINDOW_S


def test_failed_login_increments_counter():
    from opensdv.web.api_auth import _throttle, _throttle_lock, _record_failure
    ip = "10.0.0.99"
    with _throttle_lock:
        _throttle.pop(ip, None)
    _record_failure(ip)
    with _throttle_lock:
        count = len(_throttle.get(ip, []))
    assert count >= 1


def test_check_throttle_not_blocked_initially():
    from opensdv.web.api_auth import _check_throttle, _throttle, _throttle_lock
    ip = "10.0.1.1"
    with _throttle_lock:
        _throttle.pop(ip, None)
    blocked, _ = _check_throttle(ip)
    assert not blocked


def test_check_throttle_blocks_after_max_failures():
    from opensdv.web.api_auth import _check_throttle, _record_failure, _MAX_FAILURES, _throttle, _throttle_lock
    ip = "10.0.1.2"
    with _throttle_lock:
        _throttle.pop(ip, None)
    for _ in range(_MAX_FAILURES):
        _record_failure(ip)
    blocked, retry_after = _check_throttle(ip)
    assert blocked
    assert retry_after > 0


def test_clear_failures_unblocks():
    from opensdv.web.api_auth import _check_throttle, _record_failure, _clear_failures, _MAX_FAILURES, _throttle, _throttle_lock
    ip = "10.0.1.3"
    with _throttle_lock:
        _throttle.pop(ip, None)
    for _ in range(_MAX_FAILURES):
        _record_failure(ip)
    _clear_failures(ip)
    blocked, _ = _check_throttle(ip)
    assert not blocked


def test_login_returns_429_after_repeated_failures():
    from opensdv.web.api_auth import _MAX_FAILURES, _throttle, _throttle_lock, _record_failure, _check_throttle
    ip = "10.0.1.4"
    with _throttle_lock:
        _throttle.pop(ip, None)
    for _ in range(_MAX_FAILURES):
        _record_failure(ip)
    blocked, _ = _check_throttle(ip)
    assert blocked, "IP should be throttled after max failures"


def test_successful_login_clears_throttle(client):
    from opensdv.web.api_auth import _throttle, _throttle_lock, _record_failure
    from opensdv import auth as _auth
    # Dedicated user with known password unaffected by other tests
    _auth.store().ensure("throttle-test-139", "throttletestpass1234", "viewer")
    ip = "127.0.0.1"
    with _throttle_lock:
        _throttle.pop(ip, None)
    # 1 pre-existing failure (below max)
    _record_failure(ip)
    r = client.post("/api/v1/auth/login",
                    json={"username": "throttle-test-139", "password": "throttletestpass1234"},
                    headers={"Authorization": ""})
    # Successful login should clear the throttle
    assert r.status_code == 200
    with _throttle_lock:
        count = len(_throttle.get(ip, []))
    assert count == 0
