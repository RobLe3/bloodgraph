// Optional macOS Node-API adapter. No descriptor or path survives a call.
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <node_api.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>

static napi_value same(napi_env env, napi_callback_info info) {
    napi_value args[3], no, yes;
    size_t count = 3, len, copied;
    char path[PATH_MAX];
    int64_t dev;
    uint64_t ino;
    bool exact;
    struct stat s;
    if (napi_get_boolean(env, false, &no) != napi_ok ||
        napi_get_boolean(env, true, &yes) != napi_ok)
        return NULL;
    if (napi_get_cb_info(env, info, &count, args, NULL, NULL) != napi_ok || count != 3 ||
        napi_get_value_string_utf8(env, args[0], NULL, 0, &len) != napi_ok ||
        len == 0 || len >= sizeof(path) ||
        napi_get_value_string_utf8(env, args[0], path, sizeof(path), &copied) != napi_ok ||
        copied != len || path[0] != '/' || memchr(path, 0, len) != NULL ||
        napi_get_value_bigint_int64(env, args[1], &dev, &exact) != napi_ok || !exact ||
        napi_get_value_bigint_uint64(env, args[2], &ino, &exact) != napi_ok || !exact)
        return no;

    // The final component can be returned as a symlink. Require a directory.
    return fstatat(AT_FDCWD, path, &s, AT_SYMLINK_NOFOLLOW_ANY) == 0 &&
           S_ISDIR(s.st_mode) && s.st_dev == dev && s.st_ino == ino ? yes : no;
}

NAPI_MODULE_INIT() {
    // Older kernels may not implement the flag. Require a real ancestor
    // symlink rejection before exposing the fast path (macOS /tmp -> private/tmp).
    struct stat s;
    if (lstat("/tmp", &s) != 0 || !S_ISLNK(s.st_mode) ||
        fstatat(AT_FDCWD, "/tmp/.", &s, AT_SYMLINK_NOFOLLOW_ANY) == 0 || errno != ELOOP)
        return exports;
    napi_value fn;
    if (napi_create_function(env, "same", NAPI_AUTO_LENGTH, same, NULL, &fn) != napi_ok ||
        napi_set_named_property(env, exports, "same", fn) != napi_ok)
        return NULL;
    return exports;
}
