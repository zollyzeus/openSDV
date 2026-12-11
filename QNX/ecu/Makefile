QNX_BASE ?= $(HOME)/qnx800
# Source $(QNX_BASE)/qnxsdp-env.sh in your shell before running make —
# it's a shell script, not a Makefile fragment, so it can't be `include`d.

QCC      = $(QNX_BASE)/host/linux/x86_64/usr/bin/qcc
CFLAGS   = -Vgcc_ntox86_64 -Wall -O2
LDFLAGS  = -lsocket -lslog2

TARGET      = qnx_cruise_ecu
CLIENT      = qnx_ecu_client
SRC         = qnx_cruise_ecu.c
CLIENT_SRC  = qnx_ecu_client.c

IC_SCREEN     = ic_qnx_screen
IC_SCREEN_SRC = ic_qnx_screen.c

IVI     = qnx_ivi
IVI_SRC = qnx_ivi.c

BCM     = qnx_bcm
BCM_SRC = qnx_bcm.c

TCU     = qnx_tcu
TCU_SRC = qnx_tcu.c

PT     = qnx_powertrain
PT_SRC = qnx_powertrain.c

GW     = qnx_gateway
GW_SRC = qnx_gateway.c

# Linux BCM ECU for UDOO Neo Full (ARM Cortex-A9, cross-compiled on host)
LINUX_CC      = arm-linux-gnueabihf-gcc
LINUX_CFLAGS  = -O2 -pthread -Wall -Wno-unused-parameter
LINUX_BCM     = linux_bcm_ecu
LINUX_BCM_SRC = linux_bcm_ecu.c
UDOO_IP      ?= 192.168.1.12
UDOO_USER    ?= udoo

.PHONY: all clean serve deploy-screen deploy-hyp-guests linux-bcm deploy-udoo

all: $(TARGET) $(CLIENT) $(IC_SCREEN) $(IVI) $(BCM) $(TCU) $(PT) $(GW)

linux-bcm: $(LINUX_BCM)

$(LINUX_BCM): $(LINUX_BCM_SRC)
	$(LINUX_CC) $(LINUX_CFLAGS) -o $@ $<
	@echo "Built: $@ (Linux ARM ELF for UDOO Neo)"
	@file $@

deploy-udoo: $(LINUX_BCM)
	ssh $(UDOO_USER)@$(UDOO_IP) "mkdir -p /opt/hil/bin"
	scp $(LINUX_BCM) $(UDOO_USER)@$(UDOO_IP):/opt/hil/bin/
	@echo "Deployed linux_bcm_ecu to $(UDOO_USER)@$(UDOO_IP):/opt/hil/bin/"
	@echo "Run on UDOO Neo: /opt/hil/bin/linux_bcm_ecu"

deploy-hyp-guests: $(TARGET) $(IC_SCREEN) $(IVI) $(BCM) $(TCU) $(PT) $(GW)
	cp $(TARGET)    /tmp/qnx_cruise_ecu_build
	cp $(IC_SCREEN) /tmp/ic_qnx_screen_build
	cp $(IVI)       /tmp/qnx_ivi_build
	cp $(BCM)       /tmp/qnx_bcm_build
	cp $(TCU)       /tmp/qnx_tcu_build
	cp $(PT)        /tmp/qnx_powertrain_build
	cp $(GW)        /tmp/qnx_gateway_build
	@echo "All 7 domain binaries deployed to /tmp/"

$(TARGET): $(SRC) aracom.c
	$(QCC) $(CFLAGS) -o $@ $(SRC) aracom.c $(LDFLAGS)
	@echo "Built: $@ (QNX x86_64 ELF)"
	@file $@

$(CLIENT): $(CLIENT_SRC)
	$(QCC) $(CFLAGS) -o $@ $<
	@echo "Built: $@ (QNX x86_64 ELF)"
	@file $@

$(IC_SCREEN): $(IC_SCREEN_SRC)
	$(QCC) $(CFLAGS) -o $@ $< $(LDFLAGS) -lscreen -lslog2 -lsocket
	@echo "Built: $@ (QNX Screen IC HMI, x86_64)"
	@file $@

$(IVI): $(IVI_SRC)
	$(QCC) $(CFLAGS) -o $@ $< $(LDFLAGS)
	@echo "Built: $@ (IVI domain, QNX x86_64)"

$(BCM): $(BCM_SRC)
	$(QCC) $(CFLAGS) -o $@ $< $(LDFLAGS)
	@echo "Built: $@ (BCM domain, QNX x86_64)"

$(TCU): $(TCU_SRC)
	$(QCC) $(CFLAGS) -o $@ $< $(LDFLAGS)
	@echo "Built: $@ (TCU domain, QNX x86_64)"

$(PT): $(PT_SRC)
	$(QCC) $(CFLAGS) -o $@ $< $(LDFLAGS) -lm
	@echo "Built: $@ (Powertrain domain, QNX x86_64)"

$(GW): $(GW_SRC)
	$(QCC) $(CFLAGS) -o $@ $< $(LDFLAGS)
	@echo "Built: $@ (CAN Gateway domain, QNX x86_64)"

deploy-screen: $(IC_SCREEN)
	cp $(IC_SCREEN) /tmp/ic_qnx_screen_build
	@echo "Deployed to /tmp/ic_qnx_screen_build — rebuild IFS to include"

clean:
	rm -f $(TARGET) $(CLIENT) $(IC_SCREEN) $(IVI) $(BCM) $(TCU) $(PT) $(GW)

# Serve binary via HTTP so QNX guest can curl it down
serve: $(TARGET)
	@echo "Serving on http://10.0.2.2:8888 — in QNX: curl http://10.0.2.2:8888/$(TARGET) -o /tmp/$(TARGET)"
	python3 -m http.server 8888 --bind 0.0.0.0
