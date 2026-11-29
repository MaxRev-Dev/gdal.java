#include <jni.h>
#include <windows.h>
#include <stdlib.h>
#include <string.h>

/* Resolve the JNI DLL's dependencies beside it without changing global PATH. */
JNIEXPORT void JNICALL Java_io_github_maxrevdev_gdal_GdalNatives_loadWindowsLibrary(
        JNIEnv *env, jclass cls, jstring value) {
    (void)cls;
    jsize length = (*env)->GetStringLength(env, value);
    const jchar *chars = (*env)->GetStringChars(env, value, NULL);
    if (!chars) return;
    WCHAR *path = (WCHAR *)calloc((size_t)length + 1, sizeof(WCHAR));
    if (!path) {
        (*env)->ReleaseStringChars(env, value, chars);
        (*env)->ThrowNew(env, (*env)->FindClass(env, "java/lang/OutOfMemoryError"), "DLL path allocation failed");
        return;
    }
    memcpy(path, chars, (size_t)length * sizeof(WCHAR));
    (*env)->ReleaseStringChars(env, value, chars);
    HMODULE module = LoadLibraryExW(path, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    DWORD error = GetLastError();
    free(path);
    if (!module) {
        char message[128];
        wsprintfA(message, "LoadLibraryExW failed (Windows error %lu)", (unsigned long)error);
        (*env)->ThrowNew(env, (*env)->FindClass(env, "java/lang/UnsatisfiedLinkError"), message);
    }
}
