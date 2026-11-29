cmake_minimum_required(VERSION 3.16)
project(gdal_java_jni LANGUAGES C CXX)
find_package(JNI REQUIRED)
add_library(gdalalljni SHARED
  "${GDAL_GENERATED}/org/gdal/gdalconst/gdalconst_wrap.c"
  "${GDAL_GENERATED}/org/gdal/gdal/gdal_wrap.cpp"
  "${GDAL_GENERATED}/org/gdal/ogr/ogr_wrap.cpp"
  "${GDAL_GENERATED}/org/gdal/osr/osr_wrap.cpp")
target_include_directories(gdalalljni PRIVATE "${GDAL_BUNDLE}/include" ${JNI_INCLUDE_DIRS})
target_link_libraries(gdalalljni PRIVATE "${GDAL_LIBRARY}")
if(NOT MSVC)
  target_compile_options(gdalalljni PRIVATE -fno-strict-aliasing)
endif()
if(APPLE)
  set_target_properties(gdalalljni PROPERTIES INSTALL_RPATH "@loader_path" BUILD_WITH_INSTALL_RPATH TRUE)
elseif(UNIX)
  set_target_properties(gdalalljni PROPERTIES BUILD_RPATH "\$ORIGIN" INSTALL_RPATH "\$ORIGIN" BUILD_WITH_INSTALL_RPATH TRUE)
endif()
