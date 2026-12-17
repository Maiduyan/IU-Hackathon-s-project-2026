cmake_minimum_required(VERSION 3.20)
project(mlp_teacher LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if (NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "" FORCE)
endif ()

include(FetchContent)

FetchContent_Declare(
  clipper2
  GIT_REPOSITORY https://github.com/AngusJohnson/Clipper2.git
  GIT_TAG Clipper2_1.4.0
  SOURCE_SUBDIR CPP
)
FetchContent_Declare(
  nlohmann_json
  GIT_REPOSITORY https://github.com/nlohmann/json.git
  GIT_TAG v3.11.3
)
set(CLIPPER2_TESTS OFF CACHE BOOL "" FORCE)
set(CLIPPER2_EXAMPLES OFF CACHE BOOL "" FORCE)
set(CLIPPER2_UTILS OFF CACHE BOOL "" FORCE)
set(CLIPPER2_USINGZ OFF CACHE STRING "" FORCE)
FetchContent_MakeAvailable(clipper2 nlohmann_json)

add_executable(teacher main.cpp packer.cpp)
target_link_libraries(teacher PRIVATE Clipper2 nlohmann_json::nlohmann_json)
target_include_directories(teacher PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}
  ${clipper2_SOURCE_DIR}/CPP/Clipper2Lib/include)

if (MSVC)
  target_compile_options(teacher PRIVATE /O2 /W3)
else ()
  target_compile_options(teacher PRIVATE -O3 -Wall -Wextra)
endif ()
