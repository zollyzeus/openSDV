QNX_BASE  ?= $(HOME)/qnx800
MKIFS     = $(QNX_BASE)/host/linux/x86_64/usr/bin/mkifs

PROJ_ROOT := $(shell cd ../.. && pwd)
SCRIPT_DIR := $(PROJ_ROOT)/QNX/images/qemu-x86

.PHONY: all hyp judge-demo help

all: help

# Build the standard single-ECU IFS image
# (requires QNX SDP env sourced: source $(QNX_BASE)/qnxsdp-env.sh)
ifs:
	@echo "[make ifs] Building standard QNX ECU IFS..."
	@cd "$(SCRIPT_DIR)" && bash build_ifs.sh 2>/dev/null || \
		echo "  Note: build_ifs.sh not found — use mkqnximage or the existing ifs.bin"

# Build the 6-domain QNX Hypervisor host IFS
hyp:
	@echo "[make hyp] Building QNX Hypervisor host IFS..."
	@cd "$(PROJ_ROOT)/QNX/hypervisor" && bash build_hyp_ifs.sh

# One-command judge demo (single-ECU SIL + 18 integration tests + DiagLib)
# This is the target judges should run to verify the submission.
judge-demo:
	@echo "[judge-demo] Starting openSDV QNX demo..."
	@chmod +x "$(SCRIPT_DIR)/judge_demo.sh"
	@bash "$(SCRIPT_DIR)/judge_demo.sh"

# Run the hypervisor interactively (6-domain SDV SIL)
run-hyp:
	@bash "$(SCRIPT_DIR)/run_qnx_hypervisor.sh"

# Run the standard single-ECU QEMU interactively
run:
	@bash "$(SCRIPT_DIR)/run_qnx_qemu.sh"

help:
	@echo ""
	@echo "openSDV QNX Demo targets:"
	@echo "  make judge-demo  — one-command demo: boot QNX + run 18 tests (for judges)"
	@echo "  make hyp         — build 6-domain hypervisor host IFS"
	@echo "  make run-hyp     — start 6-domain QNX Hypervisor SIL"
	@echo "  make run         — start single-ECU QNX SIL"
	@echo ""
	@echo "Prerequisites:"
	@echo "  source $(HOME)/qnx800/qnxsdp-env.sh"
	@echo "  cd QNX/ecu && make && make deploy-hyp-guests"
	@echo "  cd QNX/hypervisor && make all"
	@echo ""
