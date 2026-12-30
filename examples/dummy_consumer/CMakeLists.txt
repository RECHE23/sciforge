# A standalone, EXTERNAL project that consumes SciForge exactly as a real
# ecosystem repository would — but pulled from the local source tree rather than a
# git remote, which breaks the chicken-and-egg during local bring-up (the remote
# does not exist yet). A real consumer / CI swaps SOURCE_DIR for GIT_REPOSITORY +
# GIT_TAG (pinned to a CalVer tag); the rest is identical.
cmake_minimum_required(VERSION 3.18)  # Python3's Development.Module
project(dummy_consumer LANGUAGES CXX)

include(FetchContent)
FetchContent_Declare(sciforge SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../..")
FetchContent_MakeAvailable(sciforge)

# No CXX_STANDARD: each target asks for the standard its headers need.
add_executable(dummy main.cpp)
target_link_libraries(dummy PRIVATE sciforge::test)

find_package(Python3 REQUIRED COMPONENTS Interpreter Development.Module)
Python3_add_library(dummy_binding MODULE binding.cpp)
target_link_libraries(dummy_binding PRIVATE sciforge::binding)

enable_testing()
add_test(NAME dummy COMMAND $<TARGET_FILE:dummy>)
