"""Rounds 371-380: FIBEX sub-resources, FlexRay/AI/plugins/network/users summaries."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 371: FIBEX CAN frames list ─────────────────────────────────────────

def test_fibex_frames_unknown(client):
    r = client.get("/api/v1/fibex/no_such_file/frames")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_frames_404_shape(client):
    r = client.get("/api/v1/fibex/missing_id/frames")
    assert r.status_code == 404
    data = r.get_json()
    assert "error" in data


# ── Round 372: FIBEX FlexRay clusters list ────────────────────────────────────

def test_fibex_flexray_clusters_unknown(client):
    r = client.get("/api/v1/fibex/no_such_file/flexray-clusters")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_flexray_clusters_404_shape(client):
    r = client.get("/api/v1/fibex/missing_id/flexray-clusters")
    assert r.status_code == 404


# ── Round 373: FIBEX LIN frames list ─────────────────────────────────────────

def test_fibex_lin_frames_unknown(client):
    r = client.get("/api/v1/fibex/no_such_file/lin-frames")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_lin_frames_404_shape(client):
    r = client.get("/api/v1/fibex/missing_id/lin-frames")
    assert r.status_code == 404


# ── Round 374: FlexRay summary ────────────────────────────────────────────────

def test_flexray_summary_returns_200(client):
    r = client.get("/api/v1/flexray/summary")
    assert r.status_code == 200


def test_flexray_summary_shape(client):
    r = client.get("/api/v1/flexray/summary")
    data = r.get_json()
    assert "manual_cluster_running" in data
    assert "fibex_cluster_count" in data
    assert "slots" in data
    assert "cycles" in data


def test_flexray_summary_types(client):
    r = client.get("/api/v1/flexray/summary")
    data = r.get_json()
    assert isinstance(data["manual_cluster_running"], bool)
    assert isinstance(data["fibex_cluster_count"], int)
    assert isinstance(data["slots"], int)


# ── Round 375: AI generation summary ─────────────────────────────────────────

def test_ai_summary_returns_200(client):
    r = client.get("/api/v1/ai/summary")
    assert r.status_code == 200


def test_ai_summary_shape(client):
    r = client.get("/api/v1/ai/summary")
    data = r.get_json()
    assert "generated_count" in data


def test_ai_summary_type(client):
    r = client.get("/api/v1/ai/summary")
    assert isinstance(r.get_json()["generated_count"], int)


# ── Round 376: Plugins summary ────────────────────────────────────────────────

def test_plugins_summary_returns_200(client):
    r = client.get("/api/v1/plugins/summary")
    assert r.status_code == 200


def test_plugins_summary_shape(client):
    r = client.get("/api/v1/plugins/summary")
    data = r.get_json()
    assert "extension_point_count" in data
    assert "total_plugins" in data
    assert "by_point" in data


def test_plugins_summary_types(client):
    r = client.get("/api/v1/plugins/summary")
    data = r.get_json()
    assert isinstance(data["total_plugins"], int)
    assert isinstance(data["by_point"], dict)


# ── Round 377: Network interface summary ─────────────────────────────────────

def test_network_summary_returns_200(client):
    r = client.get("/api/v1/network/summary")
    assert r.status_code == 200


def test_network_summary_shape(client):
    r = client.get("/api/v1/network/summary")
    data = r.get_json()
    assert "interface_count" in data
    assert "interfaces" in data


def test_network_summary_types(client):
    r = client.get("/api/v1/network/summary")
    data = r.get_json()
    assert isinstance(data["interface_count"], int)
    assert isinstance(data["interfaces"], list)


# ── Round 378: Users summary (admin) ─────────────────────────────────────────

def test_users_summary_returns_200(client):
    r = client.get("/api/v1/users/summary")
    assert r.status_code == 200


def test_users_summary_shape(client):
    r = client.get("/api/v1/users/summary")
    data = r.get_json()
    assert "user_count" in data
    assert "by_role" in data


def test_users_summary_types(client):
    r = client.get("/api/v1/users/summary")
    data = r.get_json()
    assert isinstance(data["user_count"], int)
    assert isinstance(data["by_role"], dict)


# ── Round 379: Recording session tags ─────────────────────────────────────────

def test_recording_session_tags_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/tags")
    assert r.status_code == 200


def test_recording_session_tags_shape(client):
    r = client.get("/api/v1/can/recording/sessions/tags")
    data = r.get_json()
    assert "tags" in data
    assert "count" in data


def test_recording_session_tags_types(client):
    r = client.get("/api/v1/can/recording/sessions/tags")
    data = r.get_json()
    assert isinstance(data["tags"], list)
    assert isinstance(data["count"], int)


def test_recording_session_tags_count_matches_tags(client):
    r = client.get("/api/v1/can/recording/sessions/tags")
    data = r.get_json()
    assert data["count"] == len(data["tags"])


# ── Round 380: ARXML clusters list ───────────────────────────────────────────

def test_arxml_clusters_unknown(client):
    r = client.get("/api/v1/arxml/no_such_id/clusters")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_clusters_404_shape(client):
    r = client.get("/api/v1/arxml/missing_id/clusters")
    assert r.status_code == 404
