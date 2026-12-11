# Head unit for QNX Screen. Needs the QNX SDP 8.0 environment (source qnxsdp-env.sh).
ARCH ?= aarch64le          # aarch64le = Raspberry Pi 4; x86_64 = the QEMU guest
QCC  ?= qcc
HOSTCC ?= /usr/bin/gcc
CORE  = hu_core.c qnx_hu.c

qnx_hu: $(CORE) hu_backend_screen.c hu_core.h hu_backend.h hu_fonts.inc
	$(QCC) -Vgcc_nto$(ARCH) -Wall -Wextra -O2 -o $@ $(CORE) hu_backend_screen.c -lscreen -lsocket -lm

# Host build for tests: same core and main, script-driven backend instead of Screen.
host: $(CORE) hu_backend_host.c hu_core.h hu_backend.h hu_fonts.inc
	PATH=/usr/bin:/bin $(HOSTCC) -Wall -Wextra -O2 -o qnx_hu_host $(CORE) hu_backend_host.c -lm

hu_core_test: hu_core.c hu_core_test.c hu_core.h hu_fonts.inc
	PATH=/usr/bin:/bin $(HOSTCC) -Wall -Wextra -O2 -o $@ hu_core.c hu_core_test.c -lm

clean:
	rm -f qnx_hu qnx_hu_host hu_core_test
.PHONY: host clean
