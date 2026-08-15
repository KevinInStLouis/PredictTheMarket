#ifndef DEBUG_LOG_H
#define DEBUG_LOG_H

#include <stdio.h>
#include <stdarg.h>

typedef enum {
    LOG_DEBUG,
    LOG_INFO,
    LOG_WARN,
    LOG_ERROR
} log_level_t;

/* Open log file. Returns 0 on success, -1 on failure. */
int log_init(const char *filepath);

/* Close log file. */
void log_close(void);

/* Write a formatted log line with timestamp and level. */
void log_write(log_level_t level, const char *module, const char *fmt, ...);

/* Convenience macros */
#define LOG_DEBUG(module, ...) log_write(LOG_DEBUG, module, __VA_ARGS__)
#define LOG_INFO(module, ...)  log_write(LOG_INFO,  module, __VA_ARGS__)
#define LOG_WARN(module, ...)  log_write(LOG_WARN,  module, __VA_ARGS__)
#define LOG_ERROR(module, ...) log_write(LOG_ERROR, module, __VA_ARGS__)

#endif /* DEBUG_LOG_H */
