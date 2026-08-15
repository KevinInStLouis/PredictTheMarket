#include "debug_log.h"
#include <windows.h>
#include <time.h>
#include <string.h>

static FILE *g_log_fp = NULL;
static CRITICAL_SECTION g_log_cs;
static int g_cs_initialized = 0;

static const char *level_str(log_level_t level) {
    switch (level) {
        case LOG_DEBUG: return "DEBUG";
        case LOG_INFO:  return "INFO ";
        case LOG_WARN:  return "WARN ";
        case LOG_ERROR: return "ERROR";
        default:        return "?????";
    }
}

int log_init(const char *filepath) {
    if (!g_cs_initialized) {
        InitializeCriticalSection(&g_log_cs);
        g_cs_initialized = 1;
    }
    EnterCriticalSection(&g_log_cs);
    if (g_log_fp) {
        fclose(g_log_fp);
        g_log_fp = NULL;
    }
    g_log_fp = fopen(filepath, "w");
    int ok = (g_log_fp != NULL);
    LeaveCriticalSection(&g_log_cs);
    return ok ? 0 : -1;
}

void log_close(void) {
    if (!g_cs_initialized) return;
    EnterCriticalSection(&g_log_cs);
    if (g_log_fp) {
        fclose(g_log_fp);
        g_log_fp = NULL;
    }
    LeaveCriticalSection(&g_log_cs);
}

void log_write(log_level_t level, const char *module, const char *fmt, ...) {
    if (!g_cs_initialized) return;
    EnterCriticalSection(&g_log_cs);
    if (!g_log_fp) {
        LeaveCriticalSection(&g_log_cs);
        return;
    }

    /* Timestamp */
    SYSTEMTIME st;
    GetLocalTime(&st);
    fprintf(g_log_fp, "[%04d-%02d-%02d %02d:%02d:%02d.%03d] [%s] %s: ",
            st.wYear, st.wMonth, st.wDay,
            st.wHour, st.wMinute, st.wSecond, st.wMilliseconds,
            level_str(level), module);

    /* Message */
    va_list args;
    va_start(args, fmt);
    vfprintf(g_log_fp, fmt, args);
    va_end(args);

    fprintf(g_log_fp, "\n");
    fflush(g_log_fp);

    /* Also mirror ERROR and WARN to stdout */
    if (level >= LOG_WARN) {
        printf("[%s] %s: ", level_str(level), module);
        va_start(args, fmt);
        vprintf(fmt, args);
        va_end(args);
        printf("\n");
    }

    LeaveCriticalSection(&g_log_cs);
}
