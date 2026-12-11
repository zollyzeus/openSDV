"""Seed-to-key algorithms for UDS SecurityAccess (0x27). The default is a demonstration XOR; a real ECU
uses its own algorithm, supplied as a plugin.

A plugin is a callable `key(seed: int) -> int` registered under a name:

    from opensdv.protocols.security import register
    register("vendor-x", lambda seed: ((seed << 3) ^ 0xA55A) & 0xFFFF)

Stored in the generic plugin registry under the "security_algorithm" extension point (opensdv/plugins.py).
"""
from opensdv import plugins

EXTENSION_POINT = "security_algorithm"


def register(name, key_fn):
    if not callable(key_fn):
        raise TypeError("a security algorithm must be callable: key(seed) -> key")
    plugins.REGISTRY.register(EXTENSION_POINT, name, key_fn)


def get(name="xor-demo"):
    if not plugins.REGISTRY.has(EXTENSION_POINT, name):
        raise KeyError(f"unknown security algorithm {name}")
    return plugins.REGISTRY.get(EXTENSION_POINT, name)


def names():
    return plugins.REGISTRY.list(EXTENSION_POINT)


register("xor-demo", lambda seed: seed ^ 0x5A3C)  # simulation only
