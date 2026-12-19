# Finds the Raspberry Pi Pico SDK.
# Order: -DPICO_SDK_PATH=..., then the PICO_SDK_PATH environment variable,
# then (only with -DPICO_SDK_FETCH_FROM_GIT=ON) a fresh download of the SDK with its submodules.
# The VS Code "Raspberry Pi Pico" extension sets PICO_SDK_PATH for you.

if (DEFINED ENV{PICO_SDK_PATH} AND (NOT PICO_SDK_PATH))
    set(PICO_SDK_PATH $ENV{PICO_SDK_PATH})
    message(STATUS "Using PICO_SDK_PATH from the environment ('${PICO_SDK_PATH}')")
endif ()

set(PICO_SDK_FETCH_FROM_GIT_TAG "2.3.1" CACHE STRING "SDK release to download when fetching")

if (NOT PICO_SDK_PATH AND PICO_SDK_FETCH_FROM_GIT)
    include(FetchContent)
    FetchContent_Declare(pico_sdk
        GIT_REPOSITORY https://github.com/raspberrypi/pico-sdk
        GIT_TAG ${PICO_SDK_FETCH_FROM_GIT_TAG}
        GIT_SUBMODULES_RECURSE TRUE)          # TinyUSB is a submodule and is needed for USB serial
    FetchContent_GetProperties(pico_sdk)
    if (NOT pico_sdk_POPULATED)
        message(STATUS "Downloading the Pico SDK ${PICO_SDK_FETCH_FROM_GIT_TAG}")
        FetchContent_Populate(pico_sdk)
    endif ()
    set(PICO_SDK_PATH ${pico_sdk_SOURCE_DIR})
endif ()

if (NOT PICO_SDK_PATH)
    message(FATAL_ERROR "Pico SDK not found. Set PICO_SDK_PATH, or configure with -DPICO_SDK_FETCH_FROM_GIT=ON")
endif ()

get_filename_component(PICO_SDK_PATH "${PICO_SDK_PATH}" REALPATH BASE_DIR "${CMAKE_BINARY_DIR}")
if (NOT EXISTS ${PICO_SDK_PATH}/pico_sdk_init.cmake)
    message(FATAL_ERROR "'${PICO_SDK_PATH}' is not a Pico SDK folder (no pico_sdk_init.cmake)")
endif ()

set(PICO_SDK_PATH ${PICO_SDK_PATH} CACHE PATH "Path to the Raspberry Pi Pico SDK" FORCE)
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)
