#include "hotkey.h"
#include "debug_log.h"
#include <windows.h>
#include <stdio.h>

#define HOTKEY_PAUSE  1  /* Ctrl+Alt+P */
#define HOTKEY_ABORT  2  /* Ctrl+Alt+Q */
#define HOTKEY_RESUME 3  /* Ctrl+Alt+R */
#define HOTKEY_EMERG  4  /* Ctrl+Alt+C */

static volatile int g_paused = 0;
static volatile int g_abort = 0;
static HANDLE g_thread = NULL;
static int g_running = 0;

static DWORD WINAPI hotkey_thread(LPVOID lpParam) {
    (void)lpParam;
    HWND hwnd = GetConsoleWindow();
    if (!hwnd) hwnd = NULL;

    if (!RegisterHotKey(NULL, HOTKEY_PAUSE, MOD_CONTROL | MOD_ALT, 'P')) {
        LOG_ERROR("hotkey", "Failed to register Ctrl+Alt+P");
    }
    if (!RegisterHotKey(NULL, HOTKEY_ABORT, MOD_CONTROL | MOD_ALT, 'Q')) {
        LOG_ERROR("hotkey", "Failed to register Ctrl+Alt+Q");
    }
    if (!RegisterHotKey(NULL, HOTKEY_RESUME, MOD_CONTROL | MOD_ALT, 'R')) {
        LOG_ERROR("hotkey", "Failed to register Ctrl+Alt+R");
    }
    if (!RegisterHotKey(NULL, HOTKEY_EMERG, MOD_CONTROL | MOD_ALT, 'C')) {
        LOG_ERROR("hotkey", "Failed to register Ctrl+Alt+C");
    }

    LOG_INFO("hotkey", "Global hotkeys registered: Ctrl+Alt+P=PAUSE, Q=ABORT, R=RESUME, C=EMERGENCY");

    MSG msg;
    while (g_running && GetMessage(&msg, NULL, 0, 0)) {
        if (msg.message == WM_HOTKEY) {
            switch (msg.wParam) {
                case HOTKEY_PAUSE:
                    g_paused = 1;
                    LOG_INFO("hotkey", "PAUSED (Ctrl+Alt+R to resume, Ctrl+Alt+Q to abort)");
                    printf("\n*** PAUSED ***  Ctrl+Alt+R = Resume | Ctrl+Alt+Q = Abort\n");
                    break;
                case HOTKEY_ABORT:
                    g_abort = 1;
                    g_paused = 0;
                    LOG_INFO("hotkey", "ABORT requested");
                    printf("\n*** ABORT ***\n");
                    break;
                case HOTKEY_RESUME:
                    g_paused = 0;
                    LOG_INFO("hotkey", "RESUMED");
                    printf("\n*** RESUMED ***\n");
                    break;
                case HOTKEY_EMERG:
                    LOG_INFO("hotkey", "EMERGENCY RELEASE");
                    printf("\n*** EMERGENCY MOUSE/KEY RELEASE ***\n");
                    /* We can't call input_sim here directly to avoid circular dep.
                       Main thread checks emergency flag. */
                    break;
            }
        }
        TranslateMessage(&msg);
        DispatchMessage(&msg);
    }

    UnregisterHotKey(NULL, HOTKEY_PAUSE);
    UnregisterHotKey(NULL, HOTKEY_ABORT);
    UnregisterHotKey(NULL, HOTKEY_RESUME);
    UnregisterHotKey(NULL, HOTKEY_EMERG);
    LOG_INFO("hotkey", "Hotkey listener stopped");
    return 0;
}

int hotkey_start(void) {
    g_running = 1;
    g_paused = 0;
    g_abort = 0;
    g_thread = CreateThread(NULL, 0, hotkey_thread, NULL, 0, NULL);
    if (!g_thread) {
        LOG_ERROR("hotkey", "CreateThread failed");
        return -1;
    }
    return 0;
}

void hotkey_stop(void) {
    g_running = 0;
    if (g_thread) {
        PostThreadMessage(GetThreadId(g_thread), WM_QUIT, 0, 0);
        WaitForSingleObject(g_thread, 2000);
        CloseHandle(g_thread);
        g_thread = NULL;
    }
}

int hotkey_is_paused(void) {
    return g_paused;
}

int hotkey_should_abort(void) {
    return g_abort;
}

void hotkey_resume(void) {
    g_paused = 0;
}

int hotkey_wait_resume_or_abort(void) {
    while (g_paused && !g_abort) {
        Sleep(100);
    }
    return g_abort ? 1 : 0;
}

void hotkey_print_help(void) {
    printf("\n");
    printf("  Hotkeys (global, work from any window):\n");
    printf("    Ctrl+Alt+P  Pause  (blocks all actions)\n");
    printf("    Ctrl+Alt+R  Resume\n");
    printf("    Ctrl+Alt+Q  Abort  (quit immediately)\n");
    printf("    Ctrl+Alt+C  Emergency mouse/key release\n");
    printf("\n");
}
