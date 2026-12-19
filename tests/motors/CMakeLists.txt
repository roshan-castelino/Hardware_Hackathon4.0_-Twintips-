cmake_minimum_required(VERSION 3.13)

# Motor checks: five small programs, one per motor, from motor_test.c. Build them all; the UF2s land in tests/uf2/.
# Easiest: tests\test.cmd (sets up the SDK, builds and flashes).
set(PICO_BOARD pico CACHE STRING "Board type")
# the slow generic flash boot code works with any flash chip, so these always start on the Glyph
set(PICO_DEFAULT_BOOT_STAGE2 boot2_generic_03h CACHE STRING "")

set(FW ${CMAKE_CURRENT_LIST_DIR}/../../firmware)
include(${FW}/pico_sdk_import.cmake)
project(ps10_motor_tests C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

foreach(pair "0;test_1_table" "1;test_2_swing" "2;test_3_probe1" "3;test_4_probe2" "4;test_5_lift_servo" "5;test_6_pins")
    list(GET pair 0 id)
    list(GET pair 1 name)
    add_executable(${name} motor_test.c)
    target_compile_definitions(${name} PRIVATE TEST_MOTOR=${id})
    target_include_directories(${name} PRIVATE ${FW}/src)      # config.h: pins and travel limits
    target_compile_options(${name} PRIVATE -Wall -Wextra)
    target_link_libraries(${name} pico_stdlib hardware_pwm)
    pico_enable_stdio_usb(${name} 1)
    pico_enable_stdio_uart(${name} 0)           # GPIO0/1 are the servo and the table limit switch
    pico_add_extra_outputs(${name})
    add_custom_command(TARGET ${name} POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy $<TARGET_FILE_DIR:${name}>/${name}.uf2 ${CMAKE_CURRENT_LIST_DIR}/../uf2/${name}.uf2)
endforeach()
