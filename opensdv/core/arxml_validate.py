"""Structural ARXML checks that do not need the (licensed) AUTOSAR XSD.

Not schema validation. Catches the defects that break generators and integration:
  * duplicate SHORT-NAME among siblings
  * *-REF / *-TREF paths that do not resolve to an element in the file
  * runnables with no timing/other event (never scheduled)
Refs outside the file (e.g. /AUTOSAR_Platform/...) are listed separately as external, not errors.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass
class Finding:
    severity: str   # "error" | "warning" | "info"
    code: str
    message: str


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _sn(el):
    for c in el:
        if _local(c.tag) == "SHORT-NAME" and c.text:
            return c.text.strip()
    return None


def validate(text, external_prefixes=("/AUTOSAR_Platform", "/AUTOSAR")):
    root = ET.fromstring(text)
    findings, paths = [], set()
    refs = []   # (tag, ref_text)
    runnable_paths, event_targets = [], set()

    def resolve(ref, base):
        """Absolute refs match directly; relative refs resolve against enclosing scopes."""
        if ref.startswith("/"):
            return ref if ref in paths else None
        parts = base.split("/")
        for i in range(len(parts), 0, -1):
            cand = "/".join(parts[:i]) + "/" + ref
            if cand in paths:
                return cand
        return None

    def walk(el, base):
        seen = {}
        for ch in el:
            name = _sn(ch)
            tag = _local(ch.tag)
            if name:
                if name in seen:
                    findings.append(Finding("error", "DUP_SHORT_NAME",
                                            f"duplicate SHORT-NAME '{name}' under {base or '/'}"))
                seen[name] = True
                p = f"{base}/{name}"
                paths.add(p)
                if tag == "RUNNABLE-ENTITY":
                    runnable_paths.append(p)
                walk(ch, p)
            else:
                if (tag.endswith("-REF") or tag.endswith("-TREF")) and ch.text and ch.text.strip():
                    refs.append((tag, ch.text.strip(), base))
                walk(ch, base)
    walk(root, "")
    for tag, ref, base in refs:
        hit = resolve(ref, base)
        if hit:
            if tag == "START-ON-EVENT-REF":
                event_targets.add(hit)
            continue
        if ref.startswith(external_prefixes):
            findings.append(Finding("info", "EXTERNAL_REF", f"{tag} -> {ref}"))
        else:
            findings.append(Finding("error", "UNRESOLVED_REF", f"{tag} -> {ref}"))
    for p in runnable_paths:
        if p not in event_targets and not p.rsplit("/", 1)[-1].endswith("_Init"):
            findings.append(Finding("warning", "RUNNABLE_NO_EVENT",
                                    f"runnable {p} has no event that starts it"))
    return findings
