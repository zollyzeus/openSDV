#!/usr/bin/env bash
# Build the C unit tests with gcov instrumentation, run them, and print line/branch coverage of the
# production sources they exercise. Usage: tools/coverage_c.sh [MIN_LINE_PERCENT]  (default 0 = report only)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UC="$ROOT/use_cases/cruise_control"
MIN="${1:-0}"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
SRC=(Application/CruiseControl/CruiseControl.c RTE/Rte_CC_Controller.c BSW/ComStack/Can_Com.c)
OBJ=()
for s in "${SRC[@]}"; do
  gcc -B/usr/bin -g -O0 --coverage -I"$UC/06_src/include" -I"$UC/06_src/BSW/ComStack" -I"$UC/06_src/RTE" \
      -I"$UC/06_src/Application/CruiseControl" -c "$UC/06_src/$s" -o "$W/$(basename "$s" .c).o"
  OBJ+=("$W/$(basename "$s" .c).o")
done
gcc -B/usr/bin -g -O0 --coverage -I"$UC/06_src/include" -I"$UC/06_src/BSW/ComStack" -I"$UC/06_src/Application/CruiseControl" \
    "$UC/07_unit_tests/c/cc_unit_test.c" "${OBJ[@]}" -o "$W/cc_unit_test"
(cd "$W" && ./cc_unit_test)

# Plant and HMI SWCs (Steering, Body, HeadUnit, InstrumentCluster) with their RTE ports.
PSRC=(Application/SteeringController/SteeringController.c Application/BodyControl/BodyControl.c Application/HeadUnit/HeadUnit.c
      Application/InstrumentCluster/InstrumentCluster.c RTE/Rte_Steering_Actuator.c RTE/Rte_BCM_Sensors.c
      RTE/Rte_HU_CC_Interface.c RTE/Rte_IC_Renderer.c BSW/ComStack/Can_Com.c)
POBJ=()
for s in "${PSRC[@]}"; do
  o="$W/p_$(basename "$s" .c).o"
  gcc -B/usr/bin -g -O0 --coverage -I"$UC/06_src/include" -I"$UC/06_src/BSW/ComStack" -I"$UC/06_src/RTE" \
      -I"$UC/06_src/Application/SteeringController" -I"$UC/06_src/Application/BodyControl" \
      -I"$UC/06_src/Application/HeadUnit" -I"$UC/06_src/Application/InstrumentCluster" -c "$UC/06_src/$s" -o "$o"
  POBJ+=("$o")
done
gcc -B/usr/bin -g -O0 --coverage -I"$UC/06_src/include" -I"$UC/06_src/BSW/ComStack" \
    -I"$UC/06_src/Application/SteeringController" -I"$UC/06_src/Application/BodyControl" \
    -I"$UC/06_src/Application/HeadUnit" -I"$UC/06_src/Application/InstrumentCluster" \
    "$UC/07_unit_tests/c/plant_unit_test.c" "${POBJ[@]}" -o "$W/plant_unit_test"
(cd "$W" && ./plant_unit_test)
pct=0
for s in "${SRC[@]}"; do
  b="$(basename "$s" .c)"
  out="$(cd "$W" && gcov -b -o . "$b.o" 2>/dev/null | awk -v f="$b.c" '$0 ~ "File .*"f"'"'"'" {getline; l=$0; getline; getline; getline; print l " | " $0; exit}')"
  printf '%-22s %s\n' "$b.c" "${out:-no data}"
  [[ "$b" == CruiseControl ]] && pct="$(sed -n 's/^Lines executed:\([0-9.]*\)%.*/\1/p' <<<"$out" | head -1)"
done
if awk -v p="${pct:-0}" -v m="$MIN" 'BEGIN{exit !(p+0 < m+0)}'; then echo "CruiseControl.c line coverage ${pct}% < required ${MIN}%"; exit 1; fi
