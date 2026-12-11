UC := $(realpath .)
GCC := /usr/bin/gcc
ARM_GCC := arm-none-eabi-gcc
ARM_OC  := arm-none-eabi-objcopy

SRCS_COMMON := \
    06_src/Application/CruiseControl/CruiseControl.c \
    06_src/Application/SteeringController/SteeringController.c \
    06_src/Application/InstrumentCluster/InstrumentCluster.c \
    06_src/Application/HeadUnit/HeadUnit.c \
    06_src/Application/BodyControl/BodyControl.c \
    06_src/BSW/ComStack/Can_Com.c \
    06_src/BSW/OS/Os_Hooks.c \
    06_src/RTE/Rte_CC_Controller.c \
    06_src/RTE/Rte_Steering_Actuator.c \
    06_src/RTE/Rte_IC_Renderer.c \
    06_src/RTE/Rte_HU_CC_Interface.c \
    06_src/RTE/Rte_BCM_Sensors.c

SRCS_SIL  := $(SRCS_COMMON) 06_src/Platform/main.c third_party/FreeRTOS_Stubs/src/FreeRTOS_SiL.c
SRCS_QEMU := $(SRCS_COMMON) 06_src/Platform/main.c 06_src/Platform/startup_stm32f4.c \
             06_src/BSW/MCAL/syscalls.c \
             third_party/FreeRTOS_Stubs/src/FreeRTOS_BM.c

INCS := \
    -Ithird_party/FreeRTOS_Stubs/include \
    -I06_src/include \
    -I06_src/BSW/ComStack \
    -I06_src/RTE \
    -I06_src/Application/CruiseControl \
    -I06_src/Application/SteeringController \
    -I06_src/Application/InstrumentCluster \
    -I06_src/Application/HeadUnit \
    -I06_src/Application/BodyControl

CFLAGS_COMMON := -g -Wall -Wextra -Wno-unused-parameter -ffunction-sections -fdata-sections
CFLAGS_SIL    := $(CFLAGS_COMMON) -DBUILD_SIL
CFLAGS_QEMU   := $(CFLAGS_COMMON) -DBUILD_QEMU -mcpu=cortex-m4 -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb

.PHONY: all sil qemu test clean

all: sil qemu

sil: build_sil/cc_usecase_sil

build_sil/cc_usecase_sil: $(SRCS_SIL)
	@mkdir -p build_sil
	B=/usr/bin PATH=/usr/bin:$$PATH $(GCC) $(CFLAGS_SIL) $(INCS) -B/usr/bin $^ \
	    -o $@ -lpthread -lm

qemu: 09_vecu/cc_usecase_qemu.elf

09_vecu/cc_usecase_qemu.elf: $(SRCS_QEMU)
	@mkdir -p 09_vecu
	$(ARM_GCC) $(CFLAGS_QEMU) $(INCS) $^ \
	    -T06_src/Platform/stm32f4.ld --specs=nano.specs --specs=nosys.specs \
	    -Wl,--gc-sections -Wl,-Map=09_vecu/cc_usecase_qemu.map -o $@
	$(ARM_OC) -O ihex $@ 09_vecu/cc_usecase_qemu.hex
	@echo "QEMU ELF: $@"

test:
	python3 -m pytest 07_unit_tests/ 08_integration_tests/ -v

clean:
	rm -rf build_sil/ 09_vecu/*.elf 09_vecu/*.hex 09_vecu/*.map
