#ifndef INPUT_SIM_H
#define INPUT_SIM_H

/* Move mouse to absolute screen coordinates.
   'duration_ms' is movement time in milliseconds (0 = instant). */
void input_move(int x, int y, int duration_ms);

/* Left click at current position. */
void input_click_left(void);

/* Right click at current position. */
void input_click_right(void);

/* Click-and-drag from (x1,y1) to (x2,y2).
   'duration_ms' is the drag duration. */
void input_drag(int x1, int y1, int x2, int y2, int duration_ms);

/* Send a key down then up. 'vk' is a Windows virtual-key code. */
void input_key_press(unsigned short vk);

/* Send a key down (hold). */
void input_key_down(unsigned short vk);

/* Send a key up (release). */
void input_key_up(unsigned short vk);

/* Send a key combination (e.g., Ctrl+C).
   First arg is the count, then pairs of (VK, down/up).
   Or use the convenience macro below. */
void input_combo(unsigned short mod_vk, unsigned short key_vk);

/* Emergency: release all mouse buttons and modifier keys. */
void input_emergency_release(void);

/* Convenience: Ctrl+C */
#define input_ctrl_c() input_combo(VK_CONTROL, 'C')
/* Convenience: Ctrl+A */
#define input_ctrl_a() input_combo(VK_CONTROL, 'A')
/* Convenience: triple-click at (x,y) */
void input_triple_click(int x, int y);

#endif /* INPUT_SIM_H */
