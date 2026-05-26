#ifndef DEMO_STUB_LOG_LOG_H
#define DEMO_STUB_LOG_LOG_H

#include <string>
#include <sstream>
#include <cstdio>

// Minimal stubs for the log macros used by the conv tiling algorithm code.
// These print to stderr so the user can see what's happening.

#define OP_LOGE(nodeType, fmt, ...) \
    do { fprintf(stderr, "[ERROR] " fmt "\n", ##__VA_ARGS__); } while (0)

#define OP_LOGD(nodeType, fmt, ...) \
    do { fprintf(stderr, "[DEBUG] " fmt "\n", ##__VA_ARGS__); } while (0)

#define OP_LOGW(nodeType, fmt, ...) \
    do { fprintf(stderr, "[WARN]  " fmt "\n", ##__VA_ARGS__); } while (0)

#define OP_LOGI(nodeType, fmt, ...) \
    do { fprintf(stderr, "[INFO]  " fmt "\n", ##__VA_ARGS__); } while (0)

// Needed by error_util.h macros
#define OP_LOGE_WITHOUT_REPORT(opName, fmt, ...) \
    OP_LOGE(opName, fmt, ##__VA_ARGS__)

#define REPORT_INNER_ERR_MSG(errCode, fmt, ...) \
    do { fprintf(stderr, "[INNER_ERR] " fmt "\n", ##__VA_ARGS__); } while (0)

#define D_OP_LOGD(opName, fmt, ...) OP_LOGD(opName, fmt, ##__VA_ARGS__)
#define D_OP_LOGI(opName, fmt, ...) OP_LOGI(opName, fmt, ##__VA_ARGS__)
#define D_OP_LOGW(opName, fmt, ...) OP_LOGW(opName, fmt, ##__VA_ARGS__)
#define D_OP_LOGE(opName, fmt, ...) OP_LOGE(opName, fmt, ##__VA_ARGS__)

#define OP_CHECK_NULL_WITH_CONTEXT(context, ptr) \
    do { if ((ptr) == nullptr) { fprintf(stderr, "[ERROR] null pointer check failed\n"); return ge::GRAPH_FAILED; } } while (0)

#endif // DEMO_STUB_LOG_LOG_H
