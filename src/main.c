#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "debug_log.h"
#include "screenshot.h"
#include "input_sim.h"
#include "http_client.h"
#include "json_parse.h"
#include "hotkey.h"

#define DEFAULT_URL      "http://192.168.1.210:11434/api/generate"
#define DEFAULT_CHAT_URL "http://192.168.1.210:11434/api/chat"
#define DEFAULT_MODEL    "llava-phi3"
#define DEFAULT_DEPTH    2
#define DEFAULT_TOKENS   512
#define DEFAULT_TEMP     0.2f

typedef struct {
    char mode[32];       /* describe, navigate, highlight, read */
    char target[256];    /* for navigate/highlight */
    char url[512];
    char chat_url[512];
    char model[64];
    int depth;
    int max_tokens;
    float temperature;
    int use_chat;        /* 0 = generate, 1 = chat */
} args_t;

static void print_banner(void) {
    printf("========================================\n");
    printf("  Vision Navigator (C)                  \n");
    printf("  LLM-driven screen automation          \n");
    printf("========================================\n\n");
}

static void print_status(const char *status, int x, int y) {
    printf("\r  Status: %-40s | Last: (%4d, %4d)          ", status, x, y);
    fflush(stdout);
}

static int check_abort(void) {
    if (hotkey_should_abort()) {
        printf("\n  ABORTED by user.\n");
        return 1;
    }
    if (hotkey_is_paused()) {
        printf("\n  PAUSED. Waiting...\n");
        if (hotkey_wait_resume_or_abort()) {
            printf("\n  ABORTED while paused.\n");
            return 1;
        }
        printf("  Resumed.\n");
    }
    return 0;
}

static int parse_args(int argc, char *argv[], args_t *a) {
    strcpy(a->mode, "describe");
    a->target[0] = '\0';
    strcpy(a->url, DEFAULT_URL);
    strcpy(a->chat_url, DEFAULT_CHAT_URL);
    strcpy(a->model, DEFAULT_MODEL);
    a->depth = DEFAULT_DEPTH;
    a->max_tokens = DEFAULT_TOKENS;
    a->temperature = DEFAULT_TEMP;
    a->use_chat = 0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) {
            strncpy(a->mode, argv[++i], sizeof(a->mode) - 1);
        } else if (strcmp(argv[i], "--target") == 0 && i + 1 < argc) {
            strncpy(a->target, argv[++i], sizeof(a->target) - 1);
        } else if (strcmp(argv[i], "--url") == 0 && i + 1 < argc) {
            strncpy(a->url, argv[++i], sizeof(a->url) - 1);
        } else if (strcmp(argv[i], "--chat-url") == 0 && i + 1 < argc) {
            strncpy(a->chat_url, argv[++i], sizeof(a->chat_url) - 1);
        } else if (strcmp(argv[i], "--model") == 0 && i + 1 < argc) {
            strncpy(a->model, argv[++i], sizeof(a->model) - 1);
        } else if (strcmp(argv[i], "--depth") == 0 && i + 1 < argc) {
            a->depth = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--max-tokens") == 0 && i + 1 < argc) {
            a->max_tokens = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--temperature") == 0 && i + 1 < argc) {
            a->temperature = (float)atof(argv[++i]);
        } else if (strcmp(argv[i], "--chat") == 0) {
            a->use_chat = 1;
        } else if (strcmp(argv[i], "--help") == 0 || strcmp(argv[i], "-h") == 0) {
            printf("Usage: vision_navigator.exe [options]\n");
            printf("  --mode MODE          describe | navigate | highlight | read\n");
            printf("  --target TEXT        Target description (navigate/highlight)\n");
            printf("  --url URL            Ollama generate endpoint\n");
            printf("  --chat-url URL       Ollama chat endpoint\n");
            printf("  --model MODEL        Model name (default: %s)\n", DEFAULT_MODEL);
            printf("  --depth N            Grid zoom depth (default: %d)\n", DEFAULT_DEPTH);
            printf("  --max-tokens N       Max tokens (default: %d)\n", DEFAULT_TOKENS);
            printf("  --temperature F      Temperature (default: %.1f)\n", DEFAULT_TEMP);
            printf("  --chat               Use /api/chat instead of /api/generate\n");
            return -1;
        }
    }
    return 0;
}

static char *ask_llm(const args_t *a, const char *prompt, const char *image_b64) {
    if (a->use_chat) {
        return http_chat(a->chat_url, a->model, prompt, image_b64, a->max_tokens, a->temperature);
    } else {
        return http_generate(a->url, a->model, prompt, image_b64, a->max_tokens, a->temperature);
    }
}

static char *extract_llm_response(const args_t *a, const char *json_text) {
    if (a->use_chat) {
        return json_extract_chat_content(json_text);
    } else {
        return json_extract_generate_response(json_text);
    }
}

static char *build_prompt_grid(const char *target) {
    static char buf[512];
    snprintf(buf, sizeof(buf),
        "The screen is divided into a 3x3 grid numbered 1-9 "
        "(top-left to bottom-right, left-to-right, top-to-bottom). "
        "Which region contains: %s? "
        "Reply with ONLY the single digit number 1-9. No explanation.",
        target);
    return buf;
}

/* static char *build_prompt_strategy(const char *target) {
    static char buf[512];
    snprintf(buf, sizeof(buf),
        "To select the text '%s', what is the best strategy? "
        "Reply with EXACTLY ONE of these words, no punctuation: triple-click, ctrl-a, click-drag",
        target);
    return buf;
} */

/* TODO: Add text-based query function for non-numeric LLM responses */
/* static char *build_prompt_drag_end(const char *target) { ... } */

/* Returns 1-9 or 0 on failure */
static int query_region(const args_t *a, const char *png_path, const char *prompt) {
    size_t png_size = 0;
    unsigned char *png_data = screenshot_read_file(png_path, &png_size);
    if (!png_data) {
        LOG_ERROR("main", "Failed to read PNG for LLM");
        return 0;
    }
    char *b64 = screenshot_base64_encode(png_data, png_size);
    free(png_data);
    if (!b64) {
        LOG_ERROR("main", "Failed to base64 encode PNG");
        return 0;
    }

    char *json = ask_llm(a, prompt, b64);
    free(b64);
    if (!json) {
        LOG_ERROR("main", "LLM request failed");
        return 0;
    }

    char *response = extract_llm_response(a, json);
    free(json);
    if (!response) {
        LOG_ERROR("main", "Failed to extract LLM response");
        return 0;
    }

    int region = json_extract_first_int(response);
    LOG_INFO("main", "LLM responded: '%s' -> region %d", response, region);
    free(response);
    return (region >= 1 && region <= 9) ? region : 0;
}

static int do_describe(const args_t *a) {
    printf("\n  [DESCRIBE] Capturing screen...\n");
    if (check_abort()) return 1;

    int w, h;
    HBITMAP bmp = screenshot_capture(&w, &h);
    if (!bmp) return 1;

    char path[512];
    SYSTEMTIME st;
    GetLocalTime(&st);
    snprintf(path, sizeof(path), "debugging/vision_navigator/ss_%04d%02d%02d_%02d%02d%02d_describe.png",
             st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    screenshot_save_png(bmp, w, h, path);

    print_status("Asking LLM to describe...", 0, 0);

    size_t png_size = 0;
    unsigned char *png_data = screenshot_read_file(path, &png_size);
    char *b64 = screenshot_base64_encode(png_data, png_size);
    free(png_data);

    char *json = ask_llm(a, "Describe what you see in this screenshot in as much detail as possible.", b64);
    free(b64);
    DeleteObject(bmp);

    if (!json) {
        printf("\n  ERROR: LLM request failed.\n");
        return 1;
    }

    char *response = extract_llm_response(a, json);
    free(json);

    printf("\n\n  === LLM DESCRIPTION ===\n\n%s\n\n", response ? response : "(no response)");
    if (response) free(response);
    return 0;
}

static int do_navigate(const args_t *a) {
    printf("\n  [NAVIGATE] Target: %s\n", a->target);
    if (check_abort()) return 1;

    int bounds[4] = {0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)};
    int cx = 0, cy = 0;

    HBITMAP bmp = NULL;
    int w = bounds[2], h = bounds[3];

    for (int level = 0; level < a->depth; level++) {
        if (check_abort()) {
            if (bmp) DeleteObject(bmp);
            return 1;
        }

        if (level == 0) {
            bmp = screenshot_capture(&w, &h);
        } else {
            /* bmp already holds cropped region from previous iteration */
        }
        if (!bmp) {
            LOG_ERROR("main", "Screenshot failed at level %d", level);
            return 1;
        }

        screenshot_draw_grid(bmp, w, h);

        char path[512];
        SYSTEMTIME st;
        GetLocalTime(&st);
        snprintf(path, sizeof(path), "debugging/vision_navigator/ss_%04d%02d%02d_%02d%02d%02d_L%d.png",
                 st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, level);
        screenshot_save_png(bmp, w, h, path);

        char status[128];
        snprintf(status, sizeof(status), "Querying LLM (zoom level %d/%d)...", level + 1, a->depth);
        print_status(status, cx, cy);

        int region = query_region(a, path, build_prompt_grid(a->target));
        if (region == 0) {
            printf("\n  ERROR: LLM did not return a valid region.\n");
            DeleteObject(bmp);
            return 1;
        }

        screenshot_cell_center(region, bounds, &cx, &cy);
        LOG_INFO("main", "Level %d: region=%d -> screen (%d, %d)", level, region, cx, cy);
        print_status("Clicking...", cx, cy);

        if (level < a->depth - 1) {
            /* Compute cell bounds for next zoom */
            int cellW = (bounds[2] - bounds[0]) / 3;
            int cellH = (bounds[3] - bounds[1]) / 3;
            int idx = region - 1;
            int col = idx % 3;
            int row = idx / 3;
            int newL = bounds[0] + col * cellW;
            int newT = bounds[1] + row * cellH;
            int newR = newL + cellW;
            int newB = newT + cellH;

            HBITMAP cropped = screenshot_crop(bmp, w, h, newL, newT, newR, newB, &w, &h);
            DeleteObject(bmp);
            bmp = cropped;
            if (!bmp) {
                LOG_ERROR("main", "Crop failed");
                return 1;
            }
            bounds[0] = newL;
            bounds[1] = newT;
            bounds[2] = newR;
            bounds[3] = newB;
        }
    }

    if (bmp) DeleteObject(bmp);

    printf("\n  Final click at (%d, %d)\n", cx, cy);
    input_move(cx, cy, 300);
    if (check_abort()) return 1;
    input_click_left();
    print_status("Done.", cx, cy);
    printf("\n");
    return 0;
}

static int do_highlight(const args_t *a) {
    printf("\n  [HIGHLIGHT] Target: %s\n", a->target);
    if (check_abort()) return 1;

    /* Step 1: Navigate to the text region */
    int bounds[4] = {0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)};
    int cx = 0, cy = 0;
    HBITMAP bmp = NULL;
    int w = bounds[2], h = bounds[3];

    for (int level = 0; level < a->depth; level++) {
        if (check_abort()) { if (bmp) DeleteObject(bmp); return 1; }

        if (level == 0) bmp = screenshot_capture(&w, &h);
        if (!bmp) { LOG_ERROR("main", "Screenshot failed"); return 1; }

        screenshot_draw_grid(bmp, w, h);
        char path[512];
        SYSTEMTIME st; GetLocalTime(&st);
        snprintf(path, sizeof(path), "debugging/vision_navigator/ss_%04d%02d%02d_%02d%02d%02d_HL%d.png",
                 st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, level);
        screenshot_save_png(bmp, w, h, path);

        int region = query_region(a, path, build_prompt_grid(a->target));
        if (region == 0) {
            printf("\n  ERROR: LLM did not return a valid region.\n");
            DeleteObject(bmp); return 1;
        }
        screenshot_cell_center(region, bounds, &cx, &cy);

        if (level < a->depth - 1) {
            int cellW = (bounds[2] - bounds[0]) / 3;
            int cellH = (bounds[3] - bounds[1]) / 3;
            int idx = region - 1;
            int col = idx % 3, row = idx / 3;
            int newL = bounds[0] + col * cellW;
            int newT = bounds[1] + row * cellH;
            int newR = newL + cellW;
            int newB = newT + cellH;
            HBITMAP cropped = screenshot_crop(bmp, w, h, newL, newT, newR, newB, &w, &h);
            DeleteObject(bmp); bmp = cropped;
            if (!bmp) { LOG_ERROR("main", "Crop failed"); return 1; }
            bounds[0] = newL; bounds[1] = newT; bounds[2] = newR; bounds[3] = newB;
        }
    }
    if (bmp) DeleteObject(bmp);

    printf("  Clicking target at (%d, %d)\n", cx, cy);
    input_move(cx, cy, 300);
    if (check_abort()) return 1;
    input_click_left();
    Sleep(200);

    /* Step 2: Ask LLM for strategy on the final zoomed region */
    /* Re-capture just the final region for strategy query */
    HBITMAP final_bmp = screenshot_capture(&w, &h); /* full screen again, or we could have kept bmp */
    /* Actually let's re-capture the full screen so the LLM sees context */
    screenshot_draw_grid(final_bmp, w, h);
    char path2[512];
    SYSTEMTIME st2; GetLocalTime(&st2);
    snprintf(path2, sizeof(path2), "debugging/vision_navigator/ss_%04d%02d%02d_%02d%02d%02d_HL_strategy.png",
             st2.wYear, st2.wMonth, st2.wDay, st2.wHour, st2.wMinute, st2.wSecond);
    screenshot_save_png(final_bmp, w, h, path2);

    print_status("Asking LLM for selection strategy...", cx, cy);
    /* TODO: query text response for strategy (triple-click/ctrl-a/click-drag) */
    /* For now, default to triple-click as it's most reliable for paragraphs */
    DeleteObject(final_bmp);
    printf("\n  Selection strategy: triple-click (default)\n");
    input_triple_click(cx, cy);
    Sleep(200);
    if (check_abort()) return 1;

    printf("  Copying to clipboard (Ctrl+C)...\n");
    input_ctrl_c();
    print_status("Highlight complete.", cx, cy);
    printf("\n");
    return 0;
}

static int do_read(const args_t *a) {
    printf("\n  [READ] Capturing screen...\n");
    if (check_abort()) return 1;

    int w, h;
    HBITMAP bmp = screenshot_capture(&w, &h);
    if (!bmp) return 1;

    char path[512];
    SYSTEMTIME st;
    GetLocalTime(&st);
    snprintf(path, sizeof(path), "debugging/vision_navigator/ss_%04d%02d%02d_%02d%02d%02d_read.png",
             st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    screenshot_save_png(bmp, w, h, path);

    print_status("Asking LLM to transcribe text...", 0, 0);

    size_t png_size = 0;
    unsigned char *png_data = screenshot_read_file(path, &png_size);
    char *b64 = screenshot_base64_encode(png_data, png_size);
    free(png_data);

    char *json = ask_llm(a, "Read and transcribe all the readable text in this screenshot.", b64);
    free(b64);
    DeleteObject(bmp);

    if (!json) {
        printf("\n  ERROR: LLM request failed.\n");
        return 1;
    }

    char *response = extract_llm_response(a, json);
    free(json);

    printf("\n\n  === TRANSCRIBED TEXT ===\n\n%s\n\n", response ? response : "(no response)");
    if (response) free(response);
    return 0;
}

int main(int argc, char *argv[]) {
    args_t a;
    if (parse_args(argc, argv, &a) < 0) {
        return 0;
    }

    print_banner();
    printf("  Mode:        %s\n", a.mode);
    printf("  Target:      %s\n", a.target[0] ? a.target : "(none)");
    printf("  URL:         %s\n", a.use_chat ? a.chat_url : a.url);
    printf("  Model:       %s\n", a.model);
    printf("  Zoom depth:  %d\n", a.depth);
    printf("  Max tokens:  %d\n", a.max_tokens);
    printf("  Temperature: %.2f\n", a.temperature);
    hotkey_print_help();

    /* Init log */
    SYSTEMTIME st;
    GetLocalTime(&st);
    char logpath[512];
    snprintf(logpath, sizeof(logpath), "debugging/vision_navigator/log_%04d%02d%02d_%02d%02d%02d.txt",
             st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    log_init(logpath);
    LOG_INFO("main", "Vision Navigator started. Mode=%s", a.mode);

    if (hotkey_start() != 0) {
        LOG_ERROR("main", "Failed to start hotkey listener");
        printf("  WARNING: Hotkeys not available.\n");
    }

    /* Small safety delay */
    printf("\n  Starting in 3 seconds... Move mouse to corner to stop.\n");
    for (int i = 3; i > 0; i--) {
        printf("  %d...\r", i);
        fflush(stdout);
        Sleep(1000);
        if (hotkey_should_abort()) {
            printf("\n  Aborted before start.\n");
            hotkey_stop();
            log_close();
            return 0;
        }
    }
    printf("  Go!    \n");

    int result = 0;
    if (strcmp(a.mode, "describe") == 0) {
        result = do_describe(&a);
    } else if (strcmp(a.mode, "navigate") == 0) {
        if (!a.target[0]) {
            printf("  ERROR: --target required for navigate mode.\n");
            result = 1;
        } else {
            result = do_navigate(&a);
        }
    } else if (strcmp(a.mode, "highlight") == 0) {
        if (!a.target[0]) {
            printf("  ERROR: --target required for highlight mode.\n");
            result = 1;
        } else {
            result = do_highlight(&a);
        }
    } else if (strcmp(a.mode, "read") == 0) {
        result = do_read(&a);
    } else {
        printf("  ERROR: Unknown mode '%s'\n", a.mode);
        result = 1;
    }

    hotkey_stop();
    LOG_INFO("main", "Vision Navigator finished with code %d", result);
    log_close();
    return result;
}
