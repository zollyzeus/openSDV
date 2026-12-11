"""Sprint 8d — SOME/IP depth: event subscription and notification.

Anchored to ic_services.json: VehicleDynamics service 0x0101, EventGroup 0x0001,
event 0x8001.  ADAS_Status service 0x0106 for CC-active event.
"""
import sys
import time

import pytest

REPO_ROOT = __import__("pathlib").Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))


# ---------------------------------------------------------------------------
# SOME/IP header / parse helpers
# ---------------------------------------------------------------------------

def test_someip_notification_message_type():
    from opensdv.protocols.someip import header, MT_NOTIFICATION, parse
    msg = header(0x0101, 0x8001, b"\x01\x02\x03", mtype=MT_NOTIFICATION)
    parsed = parse(msg)
    assert parsed["type"] == MT_NOTIFICATION
    assert parsed["service"] == 0x0101
    assert parsed["method"] == 0x8001
    assert parsed["payload"] == b"\x01\x02\x03"


# ---------------------------------------------------------------------------
# SomeIpEventGroup: programmatic subscribe + publish
# ---------------------------------------------------------------------------

def test_event_group_importable():
    from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber
    assert SomeIpEventGroup is not None
    assert SomeIpEventSubscriber is not None


def test_event_group_subscribe_and_receive():
    """EventGroup.publish_event → subscriber receives notification payload."""
    from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber

    eg = SomeIpEventGroup(service_id=0x0101, eventgroup_id=0x0001, event_id=0x8001,
                          host="127.0.0.1")
    sub = SomeIpEventSubscriber(service_id=0x0101, eventgroup_id=0x0001, event_id=0x8001,
                                host="127.0.0.1")

    # Programmatic subscription (bypass SD handshake in unit test)
    eg.subscribe("127.0.0.1", sub.port)

    sub.start()
    time.sleep(0.05)

    payload = bytes([0xAB, 0xCD, 0xEF])
    eg.publish_event(payload)
    received = sub.wait_for_event(timeout=1.0)

    sub.stop()
    eg.stop()

    assert received is not None
    assert received == payload


def test_event_group_multiple_events():
    """Subscriber receives multiple consecutive events."""
    from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber

    eg = SomeIpEventGroup(service_id=0x0102, eventgroup_id=0x0001, event_id=0x8001,
                          host="127.0.0.1")
    sub = SomeIpEventSubscriber(service_id=0x0102, eventgroup_id=0x0001, event_id=0x8001,
                                host="127.0.0.1")

    eg.subscribe("127.0.0.1", sub.port)
    sub.start()
    time.sleep(0.05)

    for i in range(5):
        eg.publish_event(bytes([i]))
        time.sleep(0.02)

    sub.stop()
    eg.stop()

    assert len(sub.events) >= 3  # allow some drops in CI


def test_event_group_subscriber_count():
    from opensdv.protocols.someip import SomeIpEventGroup
    eg = SomeIpEventGroup(service_id=0x0103, eventgroup_id=0x0001, event_id=0x8001)
    assert eg.subscriber_count() == 0
    eg.subscribe("127.0.0.1", 30601)
    eg.subscribe("127.0.0.1", 30602)
    assert eg.subscriber_count() == 2
    eg.unsubscribe("127.0.0.1", 30601)
    assert eg.subscriber_count() == 1
    eg.stop()


def test_event_group_callback_fires():
    """on_event callback is called for each received event."""
    from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber

    received = []
    eg = SomeIpEventGroup(service_id=0x0104, eventgroup_id=0x0001, event_id=0x8001,
                          host="127.0.0.1")
    sub = SomeIpEventSubscriber(service_id=0x0104, eventgroup_id=0x0001, event_id=0x8001,
                                host="127.0.0.1",
                                on_event=lambda payload: received.append(payload))

    eg.subscribe("127.0.0.1", sub.port)
    sub.start()
    time.sleep(0.05)
    eg.publish_event(b"\xFF\xFE")
    time.sleep(0.1)
    sub.stop()
    eg.stop()

    assert len(received) >= 1
    assert received[0] == b"\xFF\xFE"


# ---------------------------------------------------------------------------
# CC-specific: VehicleDynamics event (service 0x0101)
# ---------------------------------------------------------------------------

def test_vehicle_dynamics_event_notification():
    """Simulate ZonalCtrl_A_Front publishing VehicleDynamics events to IC_vECU."""
    from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber
    import struct

    # VehicleDynamics event payload: VehicleSpeed (uint16, factor 0.01)
    # speed = 80 km/h → raw = 8000
    service_id = 0x0101
    eventgroup_id = 0x0001
    event_id = 0x8001

    eg = SomeIpEventGroup(service_id=service_id, eventgroup_id=eventgroup_id,
                          event_id=event_id, host="127.0.0.1")
    sub = SomeIpEventSubscriber(service_id=service_id, eventgroup_id=eventgroup_id,
                                event_id=event_id, host="127.0.0.1")

    eg.subscribe("127.0.0.1", sub.port)
    sub.start()
    time.sleep(0.05)

    # Publish: VehicleSpeed=80 km/h = 8000 raw (factor 0.01), EngineRPM=2000 raw
    payload = struct.pack(">HH", 8000, 2000)
    eg.publish_event(payload)
    received = sub.wait_for_event(timeout=1.0)

    sub.stop()
    eg.stop()

    assert received is not None
    speed_raw, rpm_raw = struct.unpack(">HH", received[:4])
    assert speed_raw == 8000  # 80.0 km/h
    assert rpm_raw == 2000


# ---------------------------------------------------------------------------
# Existing SD offer/find still works (regression)
# ---------------------------------------------------------------------------

def test_someip_sd_offer_still_works():
    """Regression: existing unicast SD offer/find still functions after refactor."""
    from opensdv.protocols.someip import SomeIpService, SomeIpClient
    svc = SomeIpService(0x0101, host="127.0.0.1", port=0, sd_port=None, multicast=False)
    svc.start()

    client = SomeIpClient("127.0.0.1")
    result = client.call(0x0101, 0x0001, b"\x01\x02\x03", svc.port)
    svc.stop()
    client.close()

    assert result == bytes(b + 1 & 0xFF for b in b"\x01\x02\x03")
