#include "screenshot.h"
#include "debug_log.h"
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wincrypt.h>

#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "crypt32.lib")

HBITMAP screenshot_capture(int *out_width, int *out_height) {
    int screenW = GetSystemMetrics(SM_CXSCREEN);
    int screenH = GetSystemMetrics(SM_CYSCREEN);
    LOG_DEBUG("screenshot", "Screen size: %dx%d", screenW, screenH);

    HDC hScreenDC = GetDC(NULL);
    HDC hMemDC = CreateCompatibleDC(hScreenDC);

    BITMAPINFO bmi = {0};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = screenW;
    bmi.bmiHeader.biHeight = -screenH; /* top-down */
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 24;
    bmi.bmiHeader.biCompression = BI_RGB;

    void *bits = NULL;
    HBITMAP hBitmap = CreateDIBSection(hMemDC, &bmi, DIB_RGB_COLORS, &bits, NULL, 0);
    if (!hBitmap) {
        LOG_ERROR("screenshot", "CreateDIBSection failed");
        DeleteDC(hMemDC);
        ReleaseDC(NULL, hScreenDC);
        return NULL;
    }

    HBITMAP hOld = (HBITMAP)SelectObject(hMemDC, hBitmap);
    BitBlt(hMemDC, 0, 0, screenW, screenH, hScreenDC, 0, 0, SRCCOPY);
    SelectObject(hMemDC, hOld);

    DeleteDC(hMemDC);
    ReleaseDC(NULL, hScreenDC);

    *out_width = screenW;
    *out_height = screenH;
    LOG_DEBUG("screenshot", "Captured %dx%d bitmap", screenW, screenH);
    return hBitmap;
}

void screenshot_draw_grid(HBITMAP hbitmap, int width, int height) {
    HDC hMemDC = CreateCompatibleDC(NULL);
    HBITMAP hOld = (HBITMAP)SelectObject(hMemDC, hbitmap);

    /* Create pens and brushes */
    HPEN hRedPen = CreatePen(PS_SOLID, 3, RGB(255, 0, 0));
    HGDIOBJ hOldPen = SelectObject(hMemDC, hRedPen);

    int cellW = width / 3;
    int cellH = height / 3;

    /* Draw vertical lines */
    for (int i = 1; i < 3; i++) {
        int x = i * cellW;
        MoveToEx(hMemDC, x, 0, NULL);
        LineTo(hMemDC, x, height);
    }
    /* Draw horizontal lines */
    for (int i = 1; i < 3; i++) {
        int y = i * cellH;
        MoveToEx(hMemDC, 0, y, NULL);
        LineTo(hMemDC, width, y);
    }

    /* Draw numbers */
    SetBkMode(hMemDC, TRANSPARENT);
    SetTextColor(hMemDC, RGB(255, 255, 255));

    HFONT hFont = CreateFont(
        height / 12, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE,
        DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
        DEFAULT_QUALITY, DEFAULT_PITCH | FF_SWISS, "Arial");
    HGDIOBJ hOldFont = SelectObject(hMemDC, hFont);

    char num[4];
    for (int row = 0; row < 3; row++) {
        for (int col = 0; col < 3; col++) {
            int n = row * 3 + col + 1;
            snprintf(num, sizeof(num), "%d", n);
            int x = col * cellW + cellW / 2 - height / 30;
            int y = row * cellH + cellH / 2 - height / 24;
            TextOutA(hMemDC, x, y, num, (int)strlen(num));
        }
    }

    SelectObject(hMemDC, hOldFont);
    DeleteObject(hFont);
    SelectObject(hMemDC, hOldPen);
    DeleteObject(hRedPen);
    SelectObject(hMemDC, hOld);
    DeleteDC(hMemDC);
    LOG_DEBUG("screenshot", "Drew 3x3 grid overlay");
}

int screenshot_save_png(HBITMAP hbitmap, int width, int height, const char *filepath) {
    BITMAPINFO bmi = {0};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = width;
    bmi.bmiHeader.biHeight = -height;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 24;
    bmi.bmiHeader.biCompression = BI_RGB;

    int stride = ((width * 3 + 3) & ~3);
    unsigned char *row = (unsigned char *)malloc(stride);
    if (!row) return -1;

    /* stbi_write_png needs contiguous RGB data top-down.
       We read one scanline at a time into a temp buffer. */
    unsigned char *pixels = (unsigned char *)malloc(width * height * 3);
    if (!pixels) {
        free(row);
        return -1;
    }

    HDC hMemDC = CreateCompatibleDC(NULL);
    HBITMAP hOld = (HBITMAP)SelectObject(hMemDC, hbitmap);

    for (int y = 0; y < height; y++) {
        GetDIBits(hMemDC, hbitmap, y, 1, row, &bmi, DIB_RGB_COLORS);
        memcpy(pixels + y * width * 3, row, width * 3);
    }

    SelectObject(hMemDC, hOld);
    DeleteDC(hMemDC);
    free(row);

    int ok = stbi_write_png(filepath, width, height, 3, pixels, width * 3);
    free(pixels);

    if (ok) {
        LOG_DEBUG("screenshot", "Saved PNG: %s", filepath);
        return 0;
    } else {
        LOG_ERROR("screenshot", "Failed to save PNG: %s", filepath);
        return -1;
    }
}

unsigned char *screenshot_read_file(const char *filepath, size_t *out_size) {
    FILE *fp = fopen(filepath, "rb");
    if (!fp) return NULL;
    fseek(fp, 0, SEEK_END);
    long sz = ftell(fp);
    fseek(fp, 0, SEEK_SET);
    unsigned char *buf = (unsigned char *)malloc((size_t)sz);
    if (!buf) {
        fclose(fp);
        return NULL;
    }
    fread(buf, 1, (size_t)sz, fp);
    fclose(fp);
    *out_size = (size_t)sz;
    return buf;
}

char *screenshot_base64_encode(const unsigned char *data, size_t len) {
    DWORD flags = CRYPT_STRING_BASE64 | CRYPT_STRING_NOCRLF;
    DWORD outLen = 0;
    if (!CryptBinaryToStringA(data, (DWORD)len, flags, NULL, &outLen)) {
        LOG_ERROR("screenshot", "CryptBinaryToStringA size query failed");
        return NULL;
    }
    char *out = (char *)malloc(outLen);
    if (!out) return NULL;
    if (!CryptBinaryToStringA(data, (DWORD)len, flags, out, &outLen)) {
        LOG_ERROR("screenshot", "CryptBinaryToStringA encode failed");
        free(out);
        return NULL;
    }
    LOG_DEBUG("screenshot", "Base64 encoded %zu bytes -> %lu chars", len, outLen);
    return out;
}

HBITMAP screenshot_crop(HBITMAP hbitmap, int width, int height,
                        int left, int top, int right, int bottom,
                        int *out_cw, int *out_ch) {
    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (right > width) right = width;
    if (bottom > height) bottom = height;
    int cw = right - left;
    int ch = bottom - top;
    if (cw <= 0 || ch <= 0) return NULL;

    HDC hSrcDC = CreateCompatibleDC(NULL);
    HDC hDstDC = CreateCompatibleDC(NULL);
    HBITMAP hOldSrc = (HBITMAP)SelectObject(hSrcDC, hbitmap);

    BITMAPINFO bmi = {0};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = cw;
    bmi.bmiHeader.biHeight = -ch;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 24;
    bmi.bmiHeader.biCompression = BI_RGB;

    void *bits = NULL;
    HBITMAP hNew = CreateDIBSection(hDstDC, &bmi, DIB_RGB_COLORS, &bits, NULL, 0);
    if (hNew) {
        HBITMAP hOldDst = (HBITMAP)SelectObject(hDstDC, hNew);
        BitBlt(hDstDC, 0, 0, cw, ch, hSrcDC, left, top, SRCCOPY);
        SelectObject(hDstDC, hOldDst);
    }

    SelectObject(hSrcDC, hOldSrc);
    DeleteDC(hSrcDC);
    DeleteDC(hDstDC);

    *out_cw = cw;
    *out_ch = ch;
    LOG_DEBUG("screenshot", "Cropped to %dx%d at (%d,%d)", cw, ch, left, top);
    return hNew;
}

void screenshot_cell_center(int cell, const int bounds[4], int *out_x, int *out_y) {
    /* cell 1-9, bounds = {left, top, right, bottom} */
    int idx = cell - 1;
    int row = idx / 3;
    int col = idx % 3;
    int w = bounds[2] - bounds[0];
    int h = bounds[3] - bounds[1];
    int cw = w / 3;
    int ch = h / 3;
    *out_x = bounds[0] + col * cw + cw / 2;
    *out_y = bounds[1] + row * ch + ch / 2;
}
