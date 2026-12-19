cmake_minimum_required(VERSION 3.13)

# Glyph RP2040: the generic "pico" board settings work (RP2040 + QSPI flash). All pins are set in src/config.h.
set(PICO_BOARD pico CACHE STRING "Board type")

include(pico_sdk_import.cmake)

project(ps10_tester C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

if (PICO_SDK_VERSION_STRING VERSION_LESS "2.0.0")
    message(FATAL_ERROR "Pico SDK 2.0.0 or newer is needed (found ${PICO_SDK_VERSION_STRING})")
endif()

pico_sdk_init()

add_executable(ps10_tester
    src/main.c          # USB command loop, settings, flash storage
    src/hw.c            # steppers, lift servo, probe ADC
    src/motion.c        # kinematics, homing, moves
    src/tester.c        # one pad-pair test
    src/ml/ml.c         # MLP measurement classifier
)

target_include_directories(ps10_tester PRIVATE ${CMAKE_CURRENT_LIST_DIR}/src ${CMAKE_CURRENT_LIST_DIR}/src/ml)
target_compile_options(ps10_tester PRIVATE -Wall -Wextra)

target_link_libraries(ps10_tester
    pico_stdlib
    hardware_adc
    hardware_pwm
    hardware_flash
    hardware_sync
)

# USB serial for the PC link. UART is off: GPIO0/1 are the servo and the table limit switch.
pico_enable_stdio_usb(ps10_tester 1)
pico_enable_stdio_uart(ps10_tester 0)

pico_set_program_name(ps10_tester "PS10 PCB tester")
pico_set_program_version(ps10_tester "0.1")

# makes ps10_tester.uf2 (plus .elf, .bin, .hex, .map) in the build folder
pico_add_extra_outputs(ps10_tester)
