cmake_minimum_required(VERSION 3.20)
project(it_hackathon_2026 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if (NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "" FORCE)
endif ()

include(FetchContent)

# --- Phụ thuộc ngoài: tự động kéo về khi cấu hình ---
FetchContent_Declare(
  nlohmann_json
  GIT_REPOSITORY https://github.com/nlohmann/json.git
  GIT_TAG v3.11.3
)
FetchContent_Declare(
  clipper2
  GIT_REPOSITORY https://github.com/AngusJohnson/Clipper2.git
  GIT_TAG Clipper2_1.4.0
)
FetchContent_MakeAvailable(nlohmann_json clipper2)

# --- Thư viện lõi: toàn bộ logic hình học & xếp hình ---
add_library(engine_core STATIC
  engine/src/io_json.cpp
  engine/src/geometry.cpp
  engine/src/blf.cpp
  engine/src/metablock.cpp
  engine/src/optimizer.cpp
)
target_include_directories(engine_core PUBLIC engine/include)
target_link_libraries(engine_core PUBLIC nlohmann_json::nlohmann_json Clipper2::Clipper2)

if (MSVC)
  target_compile_options(engine_core PRIVATE /O2 /W3)
else ()
  target_compile_options(engine_core PRIVATE -O3 -Wall -Wextra)
endif ()

# --- File thực thi CLI ---
add_executable(solver engine/src/main.cpp)
target_link_libraries(solver PRIVATE engine_core)
