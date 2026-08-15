#define VN_CORE_EXPORTS
#include "vn_core.h"
#include "debug_log.h"
#include "screenshot.h"
#include "input_sim.h"
#include "hotkey.h"
#include <windows.h>

int vn_screenshot(const char *path, int overlay_grid) {
    int w, h;
    HBITMAP bmp = screenshot_capture(&w, &h);
    if (!bmp) return -1;
    if (overlay_grid) {
        screenshot_draw_grid(bmp, w, h);
    }
    int ok = screenshot_save_png(bmp, w, h, path);
    DeleteObject(bmp);
    return ok;
}

int vn_crop_screenshot(const char *path, const int bounds[4]) {
    int w, h;
    HBITMAP full = screenshot_capture(&w, &h);
    if (!full) return -1;
    int cw, ch;
    HBITMAP cropped = screenshot_crop(full, w, h, bounds[0], bounds[1], bounds[2], bounds[3], &cw, &ch);
    DeleteObject(full);
    if (!cropped) return -1;
    screenshot_draw_grid(cropped, cw, ch);
    int ok = screenshot_save_png(cropped, cw, ch, path);
    DeleteObject(cropped);
    return ok;
}

void vn_get_screen_size(int *out_w, int *out_h) {
    *out_w = GetSystemMetrics(SM_CXSCREEN);
    *out_h = GetSystemMetrics(SM_CYSCREEN);
}

void vn_cell_center(int cell, const int bounds[4], int *out_x, int *out_y) {
    screenshot_cell_center(cell, bounds, out_x, out_y);
}

int vn_click(int x, int y) {
    input_move(x, y, 0);
    input_click_left();
    return 0;
}

int vn_drag(int x1, int y1, int x2, int y2) {
    input_drag(x1, y1, x2, y2, 500);
    return 0;
}

int vn_key_press(int vk) {
    input_key_press((unsigned short)vk);
    return 0;
}

int vn_key_combo(int mod_vk, int key_vk) {
    input_combo((unsigned short)mod_vk, (unsigned short)key_vk);
    return 0;
}

int vn_triple_click(int x, int y) {
    input_triple_click(x, y);
    return 0;
}

int vn_emergency_release(void) {
    input_emergency_release();
    return 0;
}

int vn_start_hotkeys(void) {
    return hotkey_start();
}

void vn_stop_hotkeys(void) {
    hotkey_stop();
}

int vn_is_paused(void) {
    return hotkey_is_paused();
}

int vn_should_abort(void) {
    return hotkey_should_abort();
}

void vn_resume(void) {
    hotkey_resume();
}

int vn_log_init(const char *path) {
    return log_init(path);
}

void vn_log_close(void) {
    log_close();
}
