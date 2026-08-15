#ifndef HOTKEY_H
#define HOTKEY_H

/* Start the hotkey listener thread.
   Returns 0 on success, -1 on failure. */
int hotkey_start(void);

/* Stop the hotkey listener thread. */
void hotkey_stop(void);

/* Returns 1 if the user pressed Ctrl+Alt+P (pause). */
int hotkey_is_paused(void);

/* Returns 1 if the user pressed Ctrl+Alt+Q (abort). */
int hotkey_should_abort(void);

/* Call this to resume after a pause. */
void hotkey_resume(void);

/* Block until resumed or abort. Returns 1 if abort, 0 if resumed. */
int hotkey_wait_resume_or_abort(void);

/* Print hotkey help to console. */
void hotkey_print_help(void);

#endif /* HOTKEY_H */
