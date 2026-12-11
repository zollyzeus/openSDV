"""Command-line entry for test units: `python3 -m opensdv.testing.unit_runner --file unit.py`.

A separate module, so the decorators in opensdv.testing.units register into the one registry
this runner reads (running units.py itself as __main__ would create a second registry)."""
import sys

from opensdv.testing import units


def main(argv=None):
    import argparse
    import json
    p = argparse.ArgumentParser(prog="opensdv.testing.unit_runner")
    p.add_argument("--file", required=True)
    args = p.parse_args(argv)
    out = units.run(args.file)
    print("RESULT:" + json.dumps(out), flush=True)
    return 0 if out.get("summary", {}).get("verdict") == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
