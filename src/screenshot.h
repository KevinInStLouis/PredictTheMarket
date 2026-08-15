#ifndef SCREENSHOT_H
#define SCREENSHOT_H

#include <windows.h>

/* Capture the entire primary screen into a 24-bit RGB DIB section.
   Returns a handle to the DIB section bitmap. Caller must DeleteObject.
   out_width/out_height are filled with screen dimensions. */
HBITMAP screenshot_capture(int *out_width, int *out_height);

/* Draw a 3x3 grid overlay with numbers 1-9 on the bitmap.
   'hbitmap' must be a DIB section. */
void screenshot_draw_grid(HBITMAP hbitmap, int width, int height);

/* Save a DIB section as PNG to 'filepath' using stb_image_write.
   Returns 0 on success, -1 on failure. */
int screenshot_save_png(HBITMAP hbitmap, int width, int height, const char *filepath);

/* Read a PNG file into a malloc'd buffer. Returns pointer, sets *out_size.
   Caller must free(). Returns NULL on failure. */
unsigned char *screenshot_read_file(const char *filepath, size_t *out_size);

/* Encode raw bytes to base64 using Windows CryptBinaryToString.
   Returns malloc'd null-terminated string. Caller must free().
   Returns NULL on failure. */
char *screenshot_base64_encode(const unsigned char *data, size_t len);

/* Crop a region from a DIB section and return a new DIB section.
   Caller must DeleteObject the returned bitmap. */
HBITMAP screenshot_crop(HBITMAP hbitmap, int width, int height,
                        int left, int top, int right, int bottom,
                        int *out_cw, int *out_ch);

/* Get center coordinates of a numbered cell in a 3x3 grid.
   'cell' is 1-9. 'bounds' is (left, top, right, bottom). */
void screenshot_cell_center(int cell, const int bounds[4], int *out_x, int *out_y);

#endif /* SCREENSHOT_H */
