"""gcov source-code coverage integration for vECU test runs (Vector VVT parity).

Wraps GcovBridge so a test function can be run against a VirtualEcu with coverage
collection in one call::

    from opensdv.testing.gcov_coverage import run_with_coverage

    def my_tests(vecu_manager, ecu_id):
        vecu_manager.uart_send(ecu_id, b"some command\\n")
        ...

    report = run_with_coverage(manager, ecu_id, my_tests, output_dir="cov_out")
    print(f"Line coverage: {report.line_pct:.1f}%")
    print(f"HTML report:   {report.html_path}")

Requirements: lcov + genhtml installed; vECU binary compiled with ``-g --coverage``.
"""
from opensdv.targets.vecu import CoverageReport, GcovBridge


def run_with_coverage(manager, ecu_id: str, test_fn, output_dir: str = "coverage_report") -> CoverageReport:
    """Run *test_fn(manager, ecu_id)* against a vECU with gcov enabled.

    Handles the full lifecycle:
    1. Create a GcovBridge and inject GCOV_PREFIX into the environment.
    2. Start the vECU (or use it if already running).
    3. Call test_fn(manager, ecu_id).
    4. Flush coverage data (UART COV_FLUSH + SIGTERM fallback).
    5. Run lcov/genhtml and return a CoverageReport.

    The vECU is NOT stopped by this function — that is the caller's responsibility.
    """
    bridge = GcovBridge(manager, ecu_id)
    ecu = manager.ecus.get(ecu_id)
    already_running = ecu is not None and ecu.target is not None and ecu.target.running()

    if not already_running:
        bridge.setup_env()
        manager.start(ecu_id)
    else:
        # Already running: env was not injected at start — coverage data may be incomplete
        bridge.setup_env()

    try:
        test_fn(manager, ecu_id)
    finally:
        bridge.flush_coverage()

    return bridge.generate_report(output_dir)
