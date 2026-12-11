"""Rounds 301-310: vECU aggregate + scripting extensions."""
import io
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def uploaded_binary(client):
    """Upload a minimal ELF-like binary and return its id."""
    data = b"\x00\x01\x02\x03" + b"\xAA" * 60
    r = client.post("/api/v1/binaries",
                    data={"file": (io.BytesIO(data), "test_fw.bin")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def uploaded_script(client):
    """Upload a minimal Python event script and return its id."""
    src = b"# test script\ndef on_message(msg): pass\n"
    r = client.post("/api/v1/scripts",
                    data={"file": (io.BytesIO(src), "test_evt.py")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 301: vECU summary ───────────────────────────────────────────────────

def test_vecu_summary_returns_200(client):
    r = client.get("/api/v1/vecu/summary")
    assert r.status_code == 200


def test_vecu_summary_shape(client):
    r = client.get("/api/v1/vecu/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_platform" in data
    assert "by_state" in data


def test_vecu_summary_count_is_int(client):
    r = client.get("/api/v1/vecu/summary")
    assert isinstance(r.get_json()["count"], int)


# ── Round 302: Binary get ─────────────────────────────────────────────────────

def test_binary_get_unknown(client):
    r = client.get("/api/v1/binaries/no_such")
    assert r.status_code == 404


def test_binary_get_returns_200(client, uploaded_binary):
    r = client.get(f"/api/v1/binaries/{uploaded_binary}")
    assert r.status_code == 200


def test_binary_get_shape(client, uploaded_binary):
    r = client.get(f"/api/v1/binaries/{uploaded_binary}")
    data = r.get_json()
    assert "id" in data
    assert "filename" in data
    assert "format" in data


# ── Round 303: vECU compact status ───────────────────────────────────────────

def test_vecu_status_unknown(client):
    r = client.get("/api/v1/vecu/no_such/status")
    assert r.status_code == 404


def test_vecu_status_fields(client):
    # No vECUs by default; just confirm 404 for unknown, not 500
    r = client.get("/api/v1/vecu/fake_id/status")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 304: Binary delete ──────────────────────────────────────────────────

def test_binary_delete_unknown(client):
    r = client.delete("/api/v1/binaries/no_such")
    assert r.status_code == 404


def test_binary_delete_returns_200(client, uploaded_binary):
    r = client.delete(f"/api/v1/binaries/{uploaded_binary}")
    assert r.status_code == 200


def test_binary_delete_removes_it(client, uploaded_binary):
    client.delete(f"/api/v1/binaries/{uploaded_binary}")
    r = client.get(f"/api/v1/binaries/{uploaded_binary}")
    assert r.status_code == 404


# ── Round 305: vECU filter by platform ───────────────────────────────────────

def test_vecu_by_platform_returns_200(client):
    r = client.get("/api/v1/vecu/by-platform/MCU")
    assert r.status_code == 200


def test_vecu_by_platform_shape(client):
    r = client.get("/api/v1/vecu/by-platform/MCU")
    data = r.get_json()
    assert "platform" in data
    assert "vecus" in data
    assert "count" in data


def test_vecu_by_platform_count(client):
    r = client.get("/api/v1/vecu/by-platform/MCU")
    assert isinstance(r.get_json()["count"], int)


# ── Round 306: Scripts summary ────────────────────────────────────────────────

def test_scripts_summary_returns_200(client):
    r = client.get("/api/v1/scripts/summary")
    assert r.status_code == 200


def test_scripts_summary_shape(client):
    r = client.get("/api/v1/scripts/summary")
    data = r.get_json()
    assert "script_count" in data
    assert "run_count" in data
    assert "by_status" in data


def test_scripts_summary_count_with_script(client, uploaded_script):
    r = client.get("/api/v1/scripts/summary")
    assert r.get_json()["script_count"] >= 1


# ── Round 307: Script source ──────────────────────────────────────────────────

def test_script_source_unknown(client):
    r = client.get("/api/v1/scripts/no_such/source")
    assert r.status_code == 404


def test_script_source_returns_200(client, uploaded_script):
    r = client.get(f"/api/v1/scripts/{uploaded_script}/source")
    assert r.status_code == 200


def test_script_source_shape(client, uploaded_script):
    r = client.get(f"/api/v1/scripts/{uploaded_script}/source")
    data = r.get_json()
    assert "id" in data
    assert "name" in data
    assert "source" in data


# ── Round 308: Sysvars summary ────────────────────────────────────────────────

def test_sysvars_summary_returns_200(client):
    r = client.get("/api/v1/sysvars/summary")
    assert r.status_code == 200


def test_sysvars_summary_shape(client):
    r = client.get("/api/v1/sysvars/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_type" in data


def test_sysvars_summary_after_set(client):
    client.put("/api/v1/sysvars/test_var_308", json={"value": 42})
    r = client.get("/api/v1/sysvars/summary")
    assert r.get_json()["count"] >= 1


# ── Round 309: Eventscript run get ────────────────────────────────────────────

def test_eventscript_run_get_unknown(client):
    r = client.get("/api/v1/eventscripts/no_such_run")
    assert r.status_code == 404


def test_eventscript_run_get_missing_id(client):
    r = client.get("/api/v1/eventscripts/nonexistent_xyz")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 310: Testunit runs summary ─────────────────────────────────────────

def test_testunit_runs_summary_returns_200(client):
    r = client.get("/api/v1/testunits/runs/summary")
    assert r.status_code == 200


def test_testunit_runs_summary_shape(client):
    r = client.get("/api/v1/testunits/runs/summary")
    data = r.get_json()
    assert "run_count" in data
    assert "total_pass" in data
    assert "total_fail" in data
    assert "total_error" in data
    assert "by_verdict" in data


def test_testunit_runs_summary_empty(client):
    r = client.get("/api/v1/testunits/runs/summary")
    data = r.get_json()
    assert isinstance(data["run_count"], int)
    assert isinstance(data["total_pass"], int)
