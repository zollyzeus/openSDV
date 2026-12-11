cmake_minimum_required(VERSION 3.16)
project(CruiseControlUseCase VERSION 1.0.0 LANGUAGES C)

# ── Build target: sil | qemu ───────────────────────────────────────────────
set(BUILD_TARGET "sil" CACHE STRING "Build target: sil | qemu")
message(STATUS "BUILD_TARGET = ${BUILD_TARGET}")

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

add_compile_options(-Wall -Wextra -Wno-unused-parameter
                    -ffunction-sections -fdata-sections)

if(BUILD_TARGET STREQUAL "qemu")
    add_compile_definitions(BUILD_QEMU)
    add_compile_options(-mcpu=cortex-m4 -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb)
else()
    add_compile_definitions(BUILD_SIL)
endif()

# ── FreeRTOS stubs ─────────────────────────────────────────────────────────
set(FREERTOS_INC "${CMAKE_SOURCE_DIR}/third_party/FreeRTOS_Stubs/include")
if(BUILD_TARGET STREQUAL "sil")
    set(FREERTOS_SRC "${CMAKE_SOURCE_DIR}/third_party/FreeRTOS_Stubs/src/FreeRTOS_SiL.c")
else()
    set(FREERTOS_SRC "${CMAKE_SOURCE_DIR}/third_party/FreeRTOS_Stubs/src/FreeRTOS_BM.c")
endif()

# ── Include paths ──────────────────────────────────────────────────────────
include_directories(
    ${FREERTOS_INC}
    06_src/include
    06_src/BSW/ComStack
)

# ── Source groups ──────────────────────────────────────────────────────────
set(APP_SOURCES
    06_src/Application/CruiseControl/CruiseControl.c
    06_src/Application/SteeringController/SteeringController.c
    06_src/Application/InstrumentCluster/InstrumentCluster.c
    06_src/Application/HeadUnit/HeadUnit.c
    06_src/Application/BodyControl/BodyControl.c
)

set(BSW_SOURCES
    06_src/BSW/ComStack/Can_Com.c
    06_src/BSW/OS/Os_Hooks.c
)

if(BUILD_TARGET STREQUAL "qemu")
    list(APPEND BSW_SOURCES 06_src/BSW/MCAL/syscalls.c)
endif()

set(PLATFORM_SOURCES
    06_src/Platform/main.c
)

if(BUILD_TARGET STREQUAL "qemu")
    list(APPEND PLATFORM_SOURCES 06_src/Platform/startup_stm32f4.c)
endif()

# ── Executable ────────────────────────────────────────────────────────────
set(EXE cc_usecase_${BUILD_TARGET})
add_executable(${EXE}
    ${APP_SOURCES}
    ${BSW_SOURCES}
    ${PLATFORM_SOURCES}
    ${FREERTOS_SRC}
)

if(BUILD_TARGET STREQUAL "sil")
    target_link_libraries(${EXE} pthread m)
else()
    set(LD_SCRIPT "${CMAKE_SOURCE_DIR}/06_src/Platform/stm32f4.ld")
    target_link_options(${EXE} PRIVATE
        -mcpu=cortex-m4 -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb
        -T${LD_SCRIPT}
        --specs=nano.specs --specs=nosys.specs
        -Wl,--gc-sections
        -Wl,-Map=${CMAKE_BINARY_DIR}/${EXE}.map
    )
    add_custom_command(TARGET ${EXE} POST_BUILD
        COMMAND ${CMAKE_OBJCOPY} -O ihex $<TARGET_FILE:${EXE}> ${CMAKE_BINARY_DIR}/${EXE}.hex
        COMMENT "Generating ${EXE}.hex"
    )
endif()
