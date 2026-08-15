#ifndef VN_CORE_H
#define VN_CORE_H

#ifdef VN_CORE_EXPORTS
#define VN_API __declspec(dllexport)
#else
#define VN_API __declspec(dllimport)
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* Screenshot: capture screen, optionally overlay 3x3 grid, save as PNG.
   Returns 0 on success, -1 on failure. */
VN_API int vn_screenshot(const char *path, int overlay_grid);

/* Crop a region from the last screenshot or a new full capture.
   Used for zoom navigation. Saves cropped PNG to path.
   bounds = {left, top, right, bottom} in screen coordinates.
   Returns 0 on success. */
VN_API int vn_crop_screenshot(const char *path, const int bounds[4]);

/* Get screen dimensions. */
VN_API void vn_get_screen_size(int *out_w, int *out_h);

/* Get center of grid cell (1-9) within bounds.
   bounds = {left, top, right, bottom} */
VN_API void vn_cell_center(int cell, const int bounds[4], int *out_x, int *out_y);

/* Input simulation */
VN_API int vn_click(int x, int y);
VN_API int vn_drag(int x1, int y1, int x2, int y2);
VN_API int vn_key_press(int vk);
VN_API int vn_key_combo(int mod_vk, int key_vk);
VN_API int vn_triple_click(int x, int y);
VN_API int vn_emergency_release(void);

/* Hotkeys */
VN_API int vn_start_hotkeys(void);
VN_API void vn_stop_hotkeys(void);
VN_API int vn_is_paused(void);
VN_API int vn_should_abort(void);
VN_API void vn_resume(void);

/* Debug log */
VN_API int vn_log_init(const char *path);
VN_API void vn_log_close(void);

#ifdef __cplusplus
}
#endif

#endif /* VN_CORE_H */
