"""MCP tools for ISO/SAE 21434 security testing of the QNX SDP 8.0 ECU.

Three tools registered into the same FastMCP instance as mcp_server.py:

    qnx_security_scan()         — run all 6 ISO/SAE 21434 tests, return summary
    qnx_check_seed_entropy(n)   — request n seeds, return entropy stats
    qnx_check_session_fence(sid)— test whether a UDS SID is session-gated

Imported via late-import in mcp_server.py so @mcp.tool() fires against the
already-constructed `mcp` instance.
"""
import os
import sys

from mcp.server.fastmcp import FastMCP

try:
    from opensdv.mcp_server import mcp
except ImportError:
    mcp = FastMCP("opensdv-security")

from opensdv.diaglib import DiagSession


def _host() -> str:
    return os.environ.get("QNX_ECU_HOST", "localhost")

def _port() -> int:
    return int(os.environ.get("QNX_ECU_DOIP_PORT", "13400"))


@mcp.tool()
def qnx_security_scan() -> str:
    """Run the full ISO/SAE 21434 security test suite (6 test cases) against the QNX ECU.

    Returns a plain-text pass/fail summary and saves security_tara_report.html
    in the current working directory.

    Use this to get an overview of the ECU's security posture before drilling
    into individual threats with qnx_check_seed_entropy or qnx_check_session_fence.
    """
    import sys, os
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tc_dir = os.path.join(repo, "use_cases", "cruise_control", "14_security")
    if tc_dir not in sys.path:
        sys.path.insert(0, tc_dir)

    try:
        from security_tests import (
            TC_SEC_001, TC_SEC_002, TC_SEC_003,
            TC_SEC_004, TC_SEC_005, TC_SEC_006,
            ECU_INFO,
        )
        from opensdv.seclib import SecurityReport
    except ImportError as exc:
        return f"Import error — ensure 14_security tests are present: {exc}"

    report = SecurityReport("QNX ECU — ISO/SAE 21434 Security Audit", ECU_INFO)
    report.set_target(_host(), _port())

    try:
        report.run(TC_SEC_001, TC_SEC_002, TC_SEC_003,
                   TC_SEC_004, TC_SEC_005, TC_SEC_006)
    except ConnectionRefusedError:
        return f"QNX ECU not reachable at {_host()}:{_port()} — start QEMU first."

    lines = ["ISO/SAE 21434 Security Scan — QNX CruiseControl ECU", ""]
    passed = failed = errored = 0
    for r in report.results:
        icon = "✓" if r.verdict == "PASS" else ("✗" if r.verdict == "FAIL" else "⚠")
        lines.append(f"  {icon} {r.tc_id}  {r.tc_name:<50} {r.verdict}  ({r.duration_ms:.0f} ms)")
        if r.verdict == "PASS":   passed  += 1
        elif r.verdict == "FAIL": failed  += 1
        else:                      errored += 1

    total = passed + failed + errored
    lines.append("")
    lines.append(f"Results: {passed} PASS  {failed} FAIL  {errored} ERROR  ({passed}/{total})")

    # Save report
    out = os.path.join(os.getcwd(), "security_tara_report.html")
    try:
        report.save(out)
        lines.append(f"Report saved: {out}")
    except OSError as exc:
        lines.append(f"(could not save report: {exc})")

    return "\n".join(lines)


@mcp.tool()
def qnx_check_seed_entropy(count: int = 5) -> str:
    """Request SecurityAccess seeds `count` times and report entropy statistics.

    Args:
        count: Number of seeds to collect (1–20, default 5).

    Returns whether seeds are unique (non-replay-vulnerable) and their raw values.
    A static seed means the ECU is vulnerable to replay attacks (STRIDE: Tampering).
    """
    count = max(1, min(count, 20))
    try:
        with DiagSession(_host(), _port()) as s:
            s.uds_raw("1003")  # extended session
            seeds = []
            for i in range(count):
                resp = s.uds_raw("2701")
                if resp and resp[0] == 0x67 and len(resp) >= 3:
                    seed = resp[1:]
                    seeds.append(seed.hex().upper())
                else:
                    seeds.append(f"ERR:{resp.hex()}")
                if i < count - 1:
                    s.uds_raw("1003")  # re-enter session for next SA request
    except ConnectionRefusedError:
        return f"QNX ECU not reachable at {_host()}:{_port()} — start QEMU first."

    unique = len(set(seeds))
    is_zero = all(s == "00" * (len(seeds[0]) // 2) if seeds else False for s in seeds)
    lines = [f"SecurityAccess Seed Entropy — {count} samples"]
    for i, s in enumerate(seeds):
        lines.append(f"  Seed {i+1}: {s}")
    lines.append("")
    lines.append(f"Unique values : {unique}/{count}")
    lines.append(f"Zero seeds    : {'YES — CRITICAL VULNERABILITY' if is_zero else 'No'}")
    lines.append(f"Assessment    : {'PASS — seeds appear random' if unique == count else 'FAIL — static or low-entropy seeds detected'}")
    return "\n".join(lines)


@mcp.tool()
def qnx_check_session_fence(sid_hex: str = "31010001FF") -> str:
    """Test whether a UDS SID/subfunction is gated behind extended session.

    Sends the given UDS request in default session (0x01) and checks for
    NRC 0x22 (conditionsNotCorrect). If the ECU responds positively, the
    service is accessible without session elevation — an Elevation of Privilege risk.

    Args:
        sid_hex: UDS request bytes as hex string (e.g. "31010001FF" for RoutineControl CC enable).

    Returns the session fence verdict.
    """
    try:
        with DiagSession(_host(), _port()) as s:
            s.uds_raw("1001")  # default session
            resp = s.uds_raw(sid_hex.replace(" ", ""))
    except ConnectionRefusedError:
        return f"QNX ECU not reachable at {_host()}:{_port()} — start QEMU first."

    if not resp:
        return f"No response to 0x{sid_hex} in default session — ECU silent (unexpected)"

    if resp[0] == 0x7F and len(resp) >= 3 and resp[2] == 0x22:
        return (
            f"Session fence PASS — ECU returned NRC 0x22 (conditionsNotCorrect) "
            f"for 0x{sid_hex} in default session. Service correctly requires extended session."
        )
    elif resp[0] == 0x7F and len(resp) >= 3:
        nrc = resp[2]
        return (
            f"Session fence PARTIAL — ECU returned NRC 0x{nrc:02X} for 0x{sid_hex}. "
            f"Not the expected NRC 0x22 — verify the service restriction policy."
        )
    else:
        sid_resp = resp[0]
        return (
            f"Session fence FAIL — ECU responded POSITIVELY (SID 0x{sid_resp:02X}) "
            f"to 0x{sid_hex} in default session. Service is NOT gated — Elevation of Privilege risk!"
        )
