#include <jni.h>
#include <string>
#include "cpl_conv.h"
#include "ogr_srs_api.h"

static std::string utf8(JNIEnv *env, jbyteArray bytes) {
    const jsize size = env->GetArrayLength(bytes);
    std::string value(static_cast<size_t>(size), '\0');
    if (size) env->GetByteArrayRegion(bytes, 0, size, reinterpret_cast<jbyte *>(&value[0]));
    return value;
}

extern "C" JNIEXPORT void JNICALL
Java_io_github_maxrevdev_gdal_GdalNatives_configureNative(JNIEnv *env, jclass, jbyteArray gdal, jbyteArray proj) {
    const std::string gdalPath = utf8(env, gdal);
    const std::string projPath = utf8(env, proj);
    if (env->ExceptionCheck()) return;
    CPLSetConfigOption("GDAL_DATA", gdalPath.c_str());
    CPLSetConfigOption("PROJ_DATA", projPath.c_str());
    const char *paths[] = {projPath.c_str(), nullptr};
    OSRSetPROJSearchPaths(paths);
}
