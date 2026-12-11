"""ara::com — AUTOSAR Adaptive Communication Management binding (SWS_CM).

Wraps opensdv.protocols.someip (SomeIpService / SomeIpEventGroup / SomeIpClient)
with the ara::com Proxy/Skeleton naming pattern used by AUTOSAR Adaptive Platform
stacks.  The transport is unchanged (SOME/IP over UDP), so this module is a
pure API-shim: same wire bytes, same port, ara::com-spec method signatures.

References:
  AUTOSAR AP SWS_CM_00135 — OfferService
  AUTOSAR AP SWS_CM_00111 — StopOfferService
  AUTOSAR AP SWS_CM_00193 — event Fire-and-Forget
  AUTOSAR AP SWS_CM_00122 — FindService (blocking)
  AUTOSAR AP SWS_CM_00141 — Subscribe to EventGroup
  AUTOSAR AP SWS_CM_00196 — Method request/response
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from opensdv.protocols.someip import SomeIpService, SomeIpEventGroup, SomeIpClient


class ServiceSkeleton:
    """ara::com Skeleton pattern (SWS_CM_00135 / SWS_CM_00193).

    Wraps SomeIpService — same SOME/IP-SD OfferService on the wire.
    Usage::

        sk = ServiceSkeleton(service_id=0x0001, instance_id=0x0001, port=30500)
        sk.offer_service()
        sk.send_event(event_id=0x8001, event_group_id=1, payload=b"\\x00\\x50")
        # ...
        sk.stop_offer()
    """

    def __init__(self, service_id: int, instance_id: int = 1,
                 port: int = 30500, host: str = "127.0.0.1",
                 sd_port: int = 30490, multicast: bool = True):
        self.service_id  = service_id
        self.instance_id = instance_id
        self._host = host
        self._port = port
        self._sd_port = sd_port
        self._multicast = multicast
        self._svc = SomeIpService(
            service_id=service_id,
            instance_id=instance_id,
            host=host,
            port=port,
            sd_port=sd_port if not multicast else None,
            multicast=multicast,
        )
        self._event_groups: dict[int, SomeIpEventGroup] = {}
        self._offered = False

    # SWS_CM_00135 OfferService
    def offer_service(self) -> None:
        if not self._offered:
            self._svc.start()
            self._offered = True

    # SWS_CM_00111 StopOfferService
    def stop_offer(self) -> None:
        if self._offered:
            self._svc.stop()
            for eg in self._event_groups.values():
                eg.stop()
            self._offered = False

    # SWS_CM_00193 Fire-and-forget event publish
    def send_event(self, event_id: int, event_group_id: int,
                   payload: bytes) -> None:
        if event_group_id not in self._event_groups:
            eg = SomeIpEventGroup(
                service_id=self.service_id,
                eventgroup_id=event_group_id,
                event_id=event_id,
                host=self._host,
            )
            eg.start()
            self._event_groups[event_group_id] = eg
        self._event_groups[event_group_id].publish_event(payload)

    # Convenience: register a method handler (ara::com method request/response)
    def register_method(self, method_id: int,
                        handler: Callable[[bytes], bytes]) -> None:
        self._svc.handlers[method_id] = handler

    @property
    def port(self) -> int:
        return self._svc.port


class ServiceProxy:
    """ara::com Proxy pattern (SWS_CM_00122 / SWS_CM_00141 / SWS_CM_00196).

    Wraps SomeIpClient — same SOME/IP FindService + call() on the wire.
    Usage::

        proxy = ServiceProxy.find_service(service_id=0x0001, timeout=5.0)
        if proxy:
            resp = proxy.call_method(0x0022, 0x0001, b"\\x01\\x01", port=30500)
    """

    def __init__(self, client: SomeIpClient, service_id: int, instance_id: int):
        self._client      = client
        self.service_id   = service_id
        self.instance_id  = instance_id

    # SWS_CM_00122 FindService (blocking, returns None on timeout)
    @classmethod
    def find_service(cls, service_id: int, instance_id: int = 1,
                     host: str = "127.0.0.1", sd_port: int = 30490,
                     timeout: float = 5.0,
                     multicast: bool = True) -> Optional["ServiceProxy"]:
        client = SomeIpClient(host=host, timeout=timeout)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            offers = client.find_offers(
                listen_port=sd_port,
                wait=min(1.0, remaining),
                multicast=multicast,
            )
            for offer in offers:
                svc_id = offer.get("service")
                inst   = offer.get("instance")
                if svc_id == service_id:
                    if instance_id == 0xFFFF or inst == instance_id:
                        return cls(client, svc_id, inst)
        return None

    # SWS_CM_00196 Method call (request/response, blocking)
    def call_method(self, method_id: int, payload: bytes,
                    port: int = 30500) -> bytes:
        return self._client.call(
            service_id=self.service_id,
            method_id=method_id,
            payload=payload,
            port=port,
        )
