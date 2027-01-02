/* What the strip asks of Windows (shell_win.c) and macOS (shell_mac.m). On Linux, Blood calls X11
 * itself. Text is UTF-8. Lengths and positions are real pixels, positions from the top left of the
 * monitor that `aim` chose. */
#include <stddef.h>
#include <stdint.h>

/* Sends a command to the program that already runs. 0 when none does. */
int32_t yomibento_shell_tell(const char *command);
/* Becomes the program that runs: 0 when another one was faster or there is no desktop. */
int32_t yomibento_shell_open(void);
/* One line for each monitor: name, x, y, width, height, scale in percent, tabs between. */
int64_t yomibento_shell_monitors(char *out, size_t size);
/* The window in front: pid, monitor, 1 when it covers its monitor bare, the file of its program,
 * its left, top, width and height in ten-thousandths of the monitor with spaces between, and its title, on macOS the
 * program's name; or nothing. */
int64_t yomibento_shell_front(char *out, size_t size);
/* The same of every program with a window open, one line each; of its place only zeros. */
int64_t yomibento_shell_programs(char *out, size_t size);
/* How a program was started: its arguments, one a line, and on macOS after a form feed its environment. */
int64_t yomibento_shell_details(uint32_t pid, char *out, size_t size);
void yomibento_shell_aim(const char *monitor);
/* Puts the strip there with these pixels, premultiplied 0xAARRGGBB. */
void yomibento_shell_show(int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels);
/* Moves the strip as it is. */
void yomibento_shell_move(int32_t x, int32_t y);
void yomibento_shell_hide(void);
/* A second picture under the strip that the mouse goes through. Without a width it goes away. */
void yomibento_shell_mark(int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels);
void yomibento_shell_pointing(int32_t hand);
/* Shortcut `which` as modifier bits (Shift 1, Ctrl 4, Alt 8, Meta 64) and a key: a-z, 0-9, F1-F24, space. */
int32_t yomibento_shell_grab(int32_t which, uint32_t mods, const char *key);
void yomibento_shell_ungrab(int32_t which);
int32_t yomibento_shell_pointer_held(void);
/* Waits up to `ms` (-1: for ever) and answers one line:
 * key WHICH | typed MODS NAME | button N X Y AX AY | move X Y AX AY | up | command WORD | worker.
 * X and Y count from the strip's corner, AX and AY are on the desktop, as the monitors' places are. Empty after the wait. */
int64_t yomibento_shell_wait(int32_t ms, char *out, size_t size);
/* Writes a monitor's pixels to `path` as RGBA. 0 with the reason in `why` after a failure. */
int32_t yomibento_shell_capture(const char *monitor, const char *path, int32_t whole, uint32_t *width, uint32_t *height, char *why, size_t size);

/* The system's Japanese font. 0 when there is none. */
int32_t yomibento_shell_font(void);
void yomibento_shell_font_free(void);
/* numbers: width, height, left, top, advance. The coverage goes to `alpha` when it has room. */
int32_t yomibento_shell_glyph(uint32_t code, uint32_t size, int32_t numbers[5], uint8_t *alpha, size_t room);

/* This program again as `worker`, or `command` in a shell, with pipes. */
int32_t yomibento_shell_worker_start(const char *command);
int32_t yomibento_shell_worker_write(const uint8_t *data, size_t size);
/* 0 when nothing waits, -1 when the worker is gone. */
int64_t yomibento_shell_worker_read(uint8_t *out, size_t size);
void yomibento_shell_worker_stop(void);

/* Holds a program still; `guard` runs in a process of its own and wakes it if we vanish. */
int32_t yomibento_shell_freeze(uint32_t pid);
int32_t yomibento_shell_frozen(void);
void yomibento_shell_thaw(void);
int32_t yomibento_shell_guard(uint32_t pid);

/* One write at the end of the file, taken back when only a part fits. */
int32_t yomibento_shell_append(const char *path, const uint8_t *data, size_t size);
int32_t yomibento_shell_open_study(void);
/* Has Study, installed in the folder `data`, pronounce a Japanese word. */
int32_t yomibento_shell_say(const char *data, const char *text);
/* Puts a text where every program pastes from. 0 when that did not work. */
int32_t yomibento_shell_copy(const char *text);
/* Starting with the computer: 1 and 0 switch it on and off and answer whether that worked, -1 answers
 * whether it is on. */
int32_t yomibento_shell_startup(int32_t on);
void yomibento_shell_alert(const char *text);
