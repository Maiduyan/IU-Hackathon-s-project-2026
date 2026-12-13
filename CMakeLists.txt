cmake_minimum_required(VERSION 3.20)
project(itnest LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type")
if(MSVC)
  add_compile_options(/O2)
else()
  add_compile_options(-O3 -fno-math-errno)
endif()
add_library(clipper2 STATIC
  third_party/clipper2/src/clipper.engine.cpp
  third_party/clipper2/src/clipper.offset.cpp
  third_party/clipper2/src/clipper.rectclip.cpp
  third_party/clipper2/src/clipper.triangulation.cpp)
target_include_directories(clipper2 PUBLIC third_party/clipper2/include)
add_library(engine_core STATIC engine/src/geometry.cpp engine/src/io_json.cpp engine/src/spatial.cpp engine/src/validator.cpp engine/src/solver.cpp engine/src/periodic.cpp)
target_include_directories(engine_core PUBLIC engine/include third_party/json/include)
target_link_libraries(engine_core PRIVATE clipper2)
add_executable(solver engine/src/main.cpp)
target_link_libraries(solver PRIVATE engine_core)
if(MINGW)
  target_link_options(solver PRIVATE -static -static-libgcc -static-libstdc++)
endif()
