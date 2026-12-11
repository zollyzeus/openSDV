QNX_BASE  ?= $(HOME)/qnx800
MKIFS     = $(QNX_BASE)/host/linux/x86_64/usr/bin/mkifs
QCC       = $(QNX_BASE)/host/linux/x86_64/usr/bin/qcc

# Project root (two levels up from QNX/hypervisor/)
PROJ_ROOT := $(shell cd ../.. && pwd)
IFS_DIR   := $(PROJ_ROOT)/QNX/images/qemu-x86

SCREEN_CONF := $(IFS_DIR)/local/screen.conf

.PHONY: all guest-adas guest-cockpit guest-body guest-connectivity guest-powertrain guest-gateway hyp-ifs clean

all: guest-adas guest-cockpit guest-body guest-connectivity guest-powertrain guest-gateway
	@echo "All 6 SDV domain IFS images built."
	@echo "Next: bash build_hyp_ifs.sh  (rebuilds ifs-hyp.bin)"

# [1/6] ADAS Domain Controller (hub)
guest-adas: guest-adas/guest-adas.ifs

guest-adas/guest-adas.ifs: guest-adas/guest-adas.build
	@echo "Building ADAS domain IFS..."
	@if [ ! -f /tmp/qnx_cruise_ecu_build ]; then \
		echo "ERROR: /tmp/qnx_cruise_ecu_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	$(MKIFS) -v guest-adas/guest-adas.build guest-adas/guest-adas.ifs
	@echo "ADAS domain IFS: guest-adas/guest-adas.ifs ($$(du -h guest-adas/guest-adas.ifs | cut -f1))"

# [2/6] Digital Cockpit Domain (IC cluster + IVI)
guest-cockpit: guest-cockpit/guest-cockpit.ifs

guest-cockpit/guest-cockpit.ifs: guest-cockpit/guest-cockpit.build
	@echo "Building Digital Cockpit domain IFS..."
	@if [ ! -f /tmp/ic_qnx_screen_build ]; then \
		echo "ERROR: /tmp/ic_qnx_screen_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	@if [ ! -f /tmp/qnx_ivi_build ]; then \
		echo "ERROR: /tmp/qnx_ivi_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	@if [ ! -f "$(SCREEN_CONF)" ]; then \
		echo "ERROR: $(SCREEN_CONF) not found."; \
		exit 1; \
	fi
	@cp "$(SCREEN_CONF)" /tmp/qnx_screen.conf
	$(MKIFS) -v guest-cockpit/guest-cockpit.build guest-cockpit/guest-cockpit.ifs
	@echo "Cockpit domain IFS: guest-cockpit/guest-cockpit.ifs ($$(du -h guest-cockpit/guest-cockpit.ifs | cut -f1))"

# [3/6] Body Domain Controller (BCM)
guest-body: guest-body/guest-body.ifs

guest-body/guest-body.ifs: guest-body/guest-body.build
	@echo "Building Body domain IFS..."
	@if [ ! -f /tmp/qnx_bcm_build ]; then \
		echo "ERROR: /tmp/qnx_bcm_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	$(MKIFS) -v guest-body/guest-body.build guest-body/guest-body.ifs
	@echo "Body domain IFS: guest-body/guest-body.ifs ($$(du -h guest-body/guest-body.ifs | cut -f1))"

# [4/6] Connectivity Domain (TCU)
guest-connectivity: guest-connectivity/guest-connectivity.ifs

guest-connectivity/guest-connectivity.ifs: guest-connectivity/guest-connectivity.build
	@echo "Building Connectivity domain IFS..."
	@if [ ! -f /tmp/qnx_tcu_build ]; then \
		echo "ERROR: /tmp/qnx_tcu_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	$(MKIFS) -v guest-connectivity/guest-connectivity.build guest-connectivity/guest-connectivity.ifs
	@echo "Connectivity domain IFS: guest-connectivity/guest-connectivity.ifs ($$(du -h guest-connectivity/guest-connectivity.ifs | cut -f1))"

# [5/6] Powertrain Domain (BMS + motor)
guest-powertrain: guest-powertrain/guest-powertrain.ifs

guest-powertrain/guest-powertrain.ifs: guest-powertrain/guest-powertrain.build
	@echo "Building Powertrain domain IFS..."
	@if [ ! -f /tmp/qnx_powertrain_build ]; then \
		echo "ERROR: /tmp/qnx_powertrain_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	$(MKIFS) -v guest-powertrain/guest-powertrain.build guest-powertrain/guest-powertrain.ifs
	@echo "Powertrain IFS: guest-powertrain/guest-powertrain.ifs ($$(du -h guest-powertrain/guest-powertrain.ifs | cut -f1))"

# [6/6] CAN Gateway Domain
guest-gateway: guest-gateway/guest-gateway.ifs

guest-gateway/guest-gateway.ifs: guest-gateway/guest-gateway.build
	@echo "Building CAN Gateway domain IFS..."
	@if [ ! -f /tmp/qnx_gateway_build ]; then \
		echo "ERROR: /tmp/qnx_gateway_build not found."; \
		echo "Run: cd $(PROJ_ROOT)/QNX/ecu && source $(QNX_BASE)/qnxsdp-env.sh && make deploy-hyp-guests"; \
		exit 1; \
	fi
	$(MKIFS) -v guest-gateway/guest-gateway.build guest-gateway/guest-gateway.ifs
	@echo "Gateway IFS: guest-gateway/guest-gateway.ifs ($$(du -h guest-gateway/guest-gateway.ifs | cut -f1))"

clean:
	rm -f guest-adas/guest-adas.ifs guest-cockpit/guest-cockpit.ifs \
	      guest-body/guest-body.ifs guest-connectivity/guest-connectivity.ifs \
	      guest-powertrain/guest-powertrain.ifs guest-gateway/guest-gateway.ifs
	@echo "All 6 SDV domain IFS images removed"
