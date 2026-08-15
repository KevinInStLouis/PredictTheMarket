#include "input_sim.h"
#include "debug_log.h"
#include <windows.h>

static void send_input(INPUT *in, UINT count) {
    UINT sent = SendInput(count, in, sizeof(INPUT));
    if (sent != count) {
        LOG_WARN("input_sim", "SendInput sent %u of %u", sent, count);
    }
}

void input_move(int x, int y, int duration_ms) {
    LOG_DEBUG("input_sim", "Move to (%d, %d) over %d ms", x, y, duration_ms);
    if (duration_ms <= 0) {
        INPUT in = {0};
        in.type = INPUT_MOUSE;
        in.mi.dx = (x * 65535) / GetSystemMetrics(SM_CXSCREEN);
        in.mi.dy = (y * 65535) / GetSystemMetrics(SM_CYSCREEN);
        in.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE;
        send_input(&in, 1);
        return;
    }

    /* Smooth move in small steps */
    POINT pt;
    GetCursorPos(&pt);
    int startX = pt.x;
    int startY = pt.y;
    int steps = duration_ms / 16;
    if (steps < 1) steps = 1;
    for (int i = 1; i <= steps; i++) {
        int cx = startX + ((x - startX) * i) / steps;
        int cy = startY + ((y - startY) * i) / steps;
        INPUT in = {0};
        in.type = INPUT_MOUSE;
        in.mi.dx = (cx * 65535) / GetSystemMetrics(SM_CXSCREEN);
        in.mi.dy = (cy * 65535) / GetSystemMetrics(SM_CYSCREEN);
        in.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE;
        send_input(&in, 1);
        Sleep(16);
    }
}

void input_click_left(void) {
    LOG_DEBUG("input_sim", "Left click");
    INPUT in[2] = {0};
    in[0].type = INPUT_MOUSE;
    in[0].mi.dwFlags = MOUSEEVENTF_LEFTDOWN;
    in[1].type = INPUT_MOUSE;
    in[1].mi.dwFlags = MOUSEEVENTF_LEFTUP;
    send_input(in, 2);
    Sleep(50);
}

void input_click_right(void) {
    LOG_DEBUG("input_sim", "Right click");
    INPUT in[2] = {0};
    in[0].type = INPUT_MOUSE;
    in[0].mi.dwFlags = MOUSEEVENTF_RIGHTDOWN;
    in[1].type = INPUT_MOUSE;
    in[1].mi.dwFlags = MOUSEEVENTF_RIGHTUP;
    send_input(in, 2);
    Sleep(50);
}

void input_drag(int x1, int y1, int x2, int y2, int duration_ms) {
    LOG_DEBUG("input_sim", "Drag from (%d,%d) to (%d,%d) over %d ms", x1, y1, x2, y2, duration_ms);
    /* Move to start */
    input_move(x1, y1, 0);
    Sleep(100);
    /* Mouse down */
    INPUT down = {0};
    down.type = INPUT_MOUSE;
    down.mi.dwFlags = MOUSEEVENTF_LEFTDOWN;
    send_input(&down, 1);
    Sleep(100);
    /* Move to end */
    input_move(x2, y2, duration_ms);
    Sleep(100);
    /* Mouse up */
    INPUT up = {0};
    up.type = INPUT_MOUSE;
    up.mi.dwFlags = MOUSEEVENTF_LEFTUP;
    send_input(&up, 1);
    Sleep(100);
}

void input_key_press(unsigned short vk) {
    LOG_DEBUG("input_sim", "Key press VK=0x%X", vk);
    INPUT in[2] = {0};
    in[0].type = INPUT_KEYBOARD;
    in[0].ki.wVk = vk;
    in[1].type = INPUT_KEYBOARD;
    in[1].ki.wVk = vk;
    in[1].ki.dwFlags = KEYEVENTF_KEYUP;
    send_input(in, 2);
    Sleep(50);
}

void input_key_down(unsigned short vk) {
    INPUT in = {0};
    in.type = INPUT_KEYBOARD;
    in.ki.wVk = vk;
    send_input(&in, 1);
}

void input_key_up(unsigned short vk) {
    INPUT in = {0};
    in.type = INPUT_KEYBOARD;
    in.ki.wVk = vk;
    in.ki.dwFlags = KEYEVENTF_KEYUP;
    send_input(&in, 1);
}

void input_combo(unsigned short mod_vk, unsigned short key_vk) {
    LOG_DEBUG("input_sim", "Combo mod=0x%X key=0x%X", mod_vk, key_vk);
    input_key_down(mod_vk);
    Sleep(50);
    input_key_press(key_vk);
    Sleep(50);
    input_key_up(mod_vk);
    Sleep(50);
}

void input_emergency_release(void) {
    LOG_WARN("input_sim", "EMERGENCY RELEASE");
    INPUT in[6] = {0};
    /* Release left, right, middle mouse */
    in[0].type = INPUT_MOUSE; in[0].mi.dwFlags = MOUSEEVENTF_LEFTUP;
    in[1].type = INPUT_MOUSE; in[1].mi.dwFlags = MOUSEEVENTF_RIGHTUP;
    in[2].type = INPUT_MOUSE; in[2].mi.dwFlags = MOUSEEVENTF_MIDDLEUP;
    /* Release common modifiers */
    in[3].type = INPUT_KEYBOARD; in[3].ki.wVk = VK_CONTROL;  in[3].ki.dwFlags = KEYEVENTF_KEYUP;
    in[4].type = INPUT_KEYBOARD; in[4].ki.wVk = VK_SHIFT;    in[4].ki.dwFlags = KEYEVENTF_KEYUP;
    in[5].type = INPUT_KEYBOARD; in[5].ki.wVk = VK_MENU;     in[5].ki.dwFlags = KEYEVENTF_KEYUP;
    send_input(in, 6);
}

void input_triple_click(int x, int y) {
    LOG_DEBUG("input_sim", "Triple click at (%d, %d)", x, y);
    input_move(x, y, 0);
    Sleep(50);
    for (int i = 0; i < 3; i++) {
        input_click_left();
        Sleep(50);
    }
}
