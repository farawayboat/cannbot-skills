#ifndef DEMO_STUB_ERROR_UTIL_H
#define DEMO_STUB_ERROR_UTIL_H

#include "log/log.h"

// Minimal stubs for error_util macros used by conv tiling algorithm

#define OP_TILING_CHECK(cond, log_func, expr) \
    do {                                      \
        if (cond) {                           \
            log_func;                         \
            expr;                             \
        }                                     \
    } while (0)

#define OPS_CHECK_NULL_WITH_CONTEXT(context, ptr) \
    do { if ((ptr) == nullptr) { return ge::GRAPH_FAILED; } } while (0)

#define OPS_CHECK_NOT_NULL_WITH_CONTEXT(context, ptr) \
    do { if ((ptr) == nullptr) { return ge::GRAPH_FAILED; } } while (0)

#define OP_LOGW_IF(condition, opName, fmt, ...) \
  do {                                          \
    if (condition) {                            \
      OP_LOGW(opName, fmt, ##__VA_ARGS__);      \
    }                                           \
  } while (0)

#endif // DEMO_STUB_ERROR_UTIL_H
