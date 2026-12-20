cmake_minimum_required(VERSION 3.20)
project(lz_ai_appcontainer_probe LANGUAGES CXX)

if(NOT WIN32)
    message(FATAL_ERROR "Este prototipo deve ser compilado no Windows.")
endif()

add_executable(lz-ai-appcontainer-probe main.cpp)
target_compile_features(lz-ai-appcontainer-probe PRIVATE cxx_std_17)
target_compile_definitions(lz-ai-appcontainer-probe PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN NOMINMAX)
target_link_libraries(lz-ai-appcontainer-probe PRIVATE userenv advapi32 ws2_32)
