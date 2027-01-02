/* The strip on Windows 10 and 11: a layered window, RegisterHotKey, GDI. See shell.h. */
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "shell.h"

#define CLASS L"Yomibento" /* this, the mutex and the Run key keep the first name, so that an update meets what was there */
enum { SCREENS = 16, QUEUE = 64, LINE = 96, WORKER = WM_APP + 1, LIMIT_MS = 5 * 60 * 1000 };

typedef struct { char name[32]; RECT at; int scale; } Screen;
static Screen screens[SCREENS];
static int screen_count, aimed;
static HWND window, marker;
static HANDLE only;
static HCURSOR arrow, hand;
static int pointing;
static char queue[QUEUE][LINE];
static int first, waiting;

static wchar_t *wide(const char *text, wchar_t *out, int size) {
    if (!MultiByteToWideChar(CP_UTF8, 0, text, -1, out, size)) out[0] = 0;
    return out;
}
static void narrow(const wchar_t *text, char *out, int size) {
    if (!WideCharToMultiByte(CP_UTF8, 0, text, -1, out, size, 0, 0)) out[0] = 0;
}
static int64_t put(char *out, size_t size, const char *text) {
    size_t n = strlen(text);
    if (n > size) n = size;
    memcpy(out, text, n);
    return (int64_t)n;
}

/* Events */

static void tell(const char *line) {
    char *last = queue[(first + waiting + QUEUE - 1) % QUEUE];
    /* Only where the pointer ended up matters. */
    if (waiting && !strncmp(line, "move", 4) && !strncmp(last, "move", 4)) { snprintf(last, LINE, "%s", line); return; }
    if (waiting == QUEUE) return;
    snprintf(queue[(first + waiting++) % QUEUE], LINE, "%s", line);
}

static LRESULT CALLBACK on_message(HWND w, UINT m, WPARAM a, LPARAM b) {
    char line[LINE];
    int x = (short)LOWORD(b), y = (short)HIWORD(b);
    POINT at = {x, y};
    if (m == WM_LBUTTONDOWN || m == WM_MOUSEMOVE) ClientToScreen(w, &at);
    switch (m) {
    case WM_HOTKEY: snprintf(line, sizeof line, "key %d", (int)a); tell(line); return 0;
    case WM_LBUTTONDOWN: snprintf(line, sizeof line, "button 1 %d %d %ld %ld", x, y, at.x, at.y); tell(line); SetCapture(w); return 0;
    case WM_LBUTTONUP: ReleaseCapture(); return 0;
    case WM_CAPTURECHANGED: tell("up"); return 0;
    case WM_MOUSEWHEEL: snprintf(line, sizeof line, "button %d 0 0 0 0", (short)HIWORD(a) > 0 ? 4 : 5); tell(line); return 0;
    case WM_MOUSEMOVE: {
        /* Windows says once that the mouse left, and only when asked. */
        TRACKMOUSEEVENT t = {sizeof t, TME_LEAVE, w, 0};
        TrackMouseEvent(&t);
        snprintf(line, sizeof line, "move %d %d %ld %ld", x, y, at.x, at.y);
        tell(line);
        return 0;
    }
    case WM_MOUSELEAVE: tell("left"); return 0;
    case WM_SETCURSOR: SetCursor(pointing ? hand : arrow); return TRUE;
    /* A click must leave the game in front. */
    case WM_MOUSEACTIVATE: return MA_NOACTIVATE;
    case WM_COPYDATA: {
        const COPYDATASTRUCT *d = (const COPYDATASTRUCT *)b;
        if (d->dwData != 0x4E48 || d->cbData == 0 || d->cbData > 32) return FALSE;
        snprintf(line, sizeof line, "command %.*s", (int)d->cbData, (const char *)d->lpData);
        tell(line);
        return TRUE;
    }
    case WORKER: tell("worker"); return 0;
    case WM_ENDSESSION: if (a) yomibento_shell_thaw(); return 0;
    }
    return DefWindowProcW(w, m, a, b);
}

int32_t yomibento_shell_tell(const char *command) {
    HWND w = FindWindowW(CLASS, 0);
    if (!w) return 0;
    COPYDATASTRUCT d = {0x4E48, (DWORD)strlen(command), (void *)command};
    DWORD_PTR answer = 0;
    AllowSetForegroundWindow(ASFW_ANY);
    return SendMessageTimeoutW(w, WM_COPYDATA, 0, (LPARAM)&d, SMTO_ABORTIFHUNG, 2000, &answer) && answer;
}

int32_t yomibento_shell_open(void) {
    only = CreateMutexW(0, TRUE, L"Local\\Yomibento");
    if (!only || GetLastError() == ERROR_ALREADY_EXISTS) return 0;
    /* Real pixels on every monitor. */
    BOOL(WINAPI *aware)(HANDLE) = (BOOL(WINAPI *)(HANDLE))(void *)GetProcAddress(GetModuleHandleW(L"user32"), "SetProcessDpiAwarenessContext");
    if (aware) aware((HANDLE)-4);
    arrow = LoadCursorW(0, (LPCWSTR)IDC_ARROW);
    hand = LoadCursorW(0, (LPCWSTR)IDC_HAND);
    WNDCLASSEXW c = {sizeof c};
    c.lpfnWndProc = on_message;
    c.hInstance = GetModuleHandleW(0);
    c.lpszClassName = CLASS;
    if (!RegisterClassExW(&c)) return 0;
    window = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, CLASS, L"Ukiwa", WS_POPUP,
                             0, 0, 1, 1, 0, 0, c.hInstance, 0);
    marker = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT, L"Static", L"", WS_POPUP,
                             0, 0, 1, 1, 0, 0, c.hInstance, 0);
    return window != 0;
}

int64_t yomibento_shell_wait(int32_t ms, char *out, size_t size) {
    DWORD until = GetTickCount() + (DWORD)ms;
    for (;;) {
        MSG m;
        while (PeekMessageW(&m, 0, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); }
        if (waiting) {
            char *line = queue[first];
            first = (first + 1) % QUEUE;
            waiting--;
            return put(out, size, line);
        }
        DWORD left = INFINITE;
        if (ms >= 0) {
            left = until - GetTickCount();
            if (left == 0 || left > (DWORD)ms) return 0;
        }
        MsgWaitForMultipleObjectsEx(0, 0, left, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
    }
}

/* Monitors */

static BOOL CALLBACK on_monitor(HMONITOR m, HDC dc, LPRECT r, LPARAM p) {
    (void)dc, (void)r, (void)p;
    if (screen_count == SCREENS) return FALSE;
    MONITORINFOEXW info;
    info.cbSize = sizeof info;
    if (!GetMonitorInfoW(m, (MONITORINFO *)&info)) return TRUE;
    Screen *s = &screens[screen_count++];
    /* "\\.\DISPLAY1" */
    narrow(info.szDevice[0] == '\\' ? info.szDevice + 4 : info.szDevice, s->name, sizeof s->name);
    s->at = info.rcMonitor;
    static HRESULT(WINAPI *dpi_of)(HMONITOR, int, UINT *, UINT *);
    if (!dpi_of) dpi_of = (HRESULT(WINAPI *)(HMONITOR, int, UINT *, UINT *))(void *)GetProcAddress(LoadLibraryW(L"shcore"), "GetDpiForMonitor");
    UINT x = 96, y = 96;
    if (dpi_of) dpi_of(m, 0, &x, &y);
    s->scale = (int)(y * 100 / 96);
    return TRUE;
}
static void look(void) {
    screen_count = 0;
    EnumDisplayMonitors(0, 0, on_monitor, 0);
}
static int find(const char *name) {
    for (int i = 0; i < screen_count; i++) if (!strcmp(screens[i].name, name)) return i;
    for (int i = 0; i < screen_count; i++) if (!screens[i].at.left && !screens[i].at.top) return i;
    return 0;
}

int64_t yomibento_shell_monitors(char *out, size_t size) {
    char all[SCREENS * 96] = "";
    look();
    for (int i = 0; i < screen_count; i++) {
        Screen *s = &screens[i];
        snprintf(all + strlen(all), sizeof all - strlen(all), "%s\t%ld\t%ld\t%ld\t%ld\t%d\n", s->name, s->at.left, s->at.top,
                 s->at.right - s->at.left, s->at.bottom - s->at.top, s->scale);
    }
    return put(out, size, all);
}

void yomibento_shell_aim(const char *monitor) {
    look();
    aimed = find(monitor);
}

static void file_of(DWORD pid, char *out, int size) {
    wchar_t path[MAX_PATH * 2] = L"";
    DWORD length = MAX_PATH * 2;
    HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (p) { QueryFullProcessImageNameW(p, 0, path, &length); CloseHandle(p); }
    narrow(path, out, size);
}
static void title_of(HWND w, char *out, int size) {
    wchar_t title[200] = L"";
    GetWindowTextW(w, title, 200);
    for (wchar_t *c = title; *c; c++) if (*c < 32) *c = ' ';
    narrow(title, out, size);
}

typedef struct { char *out; size_t size, at; } Lines;
static BOOL CALLBACK on_program(HWND w, LPARAM p) {
    Lines *all = (Lines *)p;
    static HRESULT(WINAPI *ask)(HWND, DWORD, void *, DWORD);
    if (!ask) ask = (HRESULT(WINAPI *)(HWND, DWORD, void *, DWORD))(void *)GetProcAddress(LoadLibraryW(L"dwmapi"), "DwmGetWindowAttribute");
    /* What the task bar shows: no tools, nothing owned by another window, nothing that Windows keeps out of sight (14, DWMWA_CLOAKED). */
    DWORD hidden = 0, pid = 0;
    if (ask) ask(w, 14, &hidden, sizeof hidden);
    if (!IsWindowVisible(w) || hidden || GetWindow(w, GW_OWNER) || (GetWindowLongW(w, GWL_EXSTYLE) & WS_EX_TOOLWINDOW) || w == GetShellWindow()) return TRUE;
    char file[MAX_PATH * 6], title[800], line[MAX_PATH * 6 + 900];
    GetWindowThreadProcessId(w, &pid);
    title_of(w, title, sizeof title);
    if (!title[0] || pid == GetCurrentProcessId()) return TRUE;
    file_of(pid, file, sizeof file);
    int n = snprintf(line, sizeof line, "%lu\t\t0\t%s\t0 0 0 0\t%s\n", pid, file, title);
    if (n <= 0 || all->at + (size_t)n + 1 > all->size) return FALSE;
    memcpy(all->out + all->at, line, (size_t)n);
    all->at += (size_t)n;
    return TRUE;
}
int64_t yomibento_shell_programs(char *out, size_t size) {
    Lines all = {out, size, 0};
    EnumWindows(on_program, (LPARAM)&all);
    return (int64_t)all.at;
}

int64_t yomibento_shell_front(char *out, size_t size) {
    HWND w = GetForegroundWindow();
    if (!w || w == window) return 0;
    DWORD pid = 0;
    GetWindowThreadProcessId(w, &pid);
    MONITORINFOEXW info;
    info.cbSize = sizeof info;
    RECT r;
    if (!GetMonitorInfoW(MonitorFromWindow(w, MONITOR_DEFAULTTONEAREST), (MONITORINFO *)&info) || !GetWindowRect(w, &r)) return 0;
    RECT m = info.rcMonitor;
    int covers = r.left <= m.left && r.top <= m.top && r.right >= m.right && r.bottom >= m.bottom;
    if ((GetWindowLongW(w, GWL_STYLE) & WS_CAPTION) == WS_CAPTION || IsZoomed(w) || w == GetShellWindow()) covers = 0;
    char name[MAX_PATH * 6], title[800], screen[32], line[MAX_PATH * 6 + 1000];
    file_of(pid, name, sizeof name);
    title_of(w, title, sizeof title);
    narrow(info.szDevice[0] == '\\' ? info.szDevice + 4 : info.szDevice, screen, sizeof screen);
    long wide = max(m.right - m.left, 1), tall = max(m.bottom - m.top, 1);
    POINT p = {m.left - wide, m.top};
    GetCursorPos(&p);
    snprintf(line, sizeof line, "%lu\t%s\t%d\t%s\t%ld %ld %ld %ld %ld %ld\t%s", pid, screen, covers, name, MulDiv(r.left - m.left, 10000, wide),
             MulDiv(r.top - m.top, 10000, tall), MulDiv(r.right - r.left, 10000, wide), MulDiv(r.bottom - r.top, 10000, tall),
             (long)MulDiv(p.x - m.left, 10000, wide), (long)MulDiv(p.y - m.top, 10000, tall), title);
    return put(out, size, line);
}

int64_t yomibento_shell_details(uint32_t pid, char *out, size_t size) {
    typedef LONG(NTAPI *Ask)(HANDLE, int, void *, ULONG, ULONG *);
    Ask ask = (Ask)(void *)GetProcAddress(GetModuleHandleW(L"ntdll"), "NtQueryInformationProcess");
    HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    /* The system's own answer (ProcessCommandLineInformation): a length, its room, and where the text is. */
    struct { USHORT length, room; wchar_t *text; } *told = calloc(1, 70000);
    ULONG used = 0;
    size_t at = 0;
    if (ask && p && told && ask(p, 60, told, 69990, &used) >= 0 && told->text) {
        int count = 0;
        told->text[told->length / 2] = 0;
        wchar_t **all = CommandLineToArgvW(told->text, &count);
        for (int i = 0; all && i < count; i++) {
            for (wchar_t *c = all[i]; *c; c++) if (*c < 32) *c = ' ';
            int n = WideCharToMultiByte(CP_UTF8, 0, all[i], -1, 0, 0, 0, 0);
            if (n <= 0 || at + (size_t)n + 1 > size) break;
            if (at) out[at++] = '\n';
            WideCharToMultiByte(CP_UTF8, 0, all[i], -1, out + at, n, 0, 0);
            at += (size_t)n - 1;
        }
        if (all) LocalFree(all);
    }
    free(told);
    if (p) CloseHandle(p);
    return (int64_t)at;
}

/* The strip */

static void show(HWND which, int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels) {
    if (aimed >= screen_count || w <= 0 || h <= 0) return;
    BITMAPINFO info = {{sizeof(BITMAPINFOHEADER), w, -h, 1, 32, BI_RGB, 0, 0, 0, 0, 0}, {{0}}};
    void *bits = 0;
    HDC dc = CreateCompatibleDC(0);
    HBITMAP picture = CreateDIBSection(dc, &info, DIB_RGB_COLORS, &bits, 0, 0);
    if (picture) {
        memcpy(bits, pixels, (size_t)w * h * 4);
        HGDIOBJ old = SelectObject(dc, picture);
        POINT to = {screens[aimed].at.left + x, screens[aimed].at.top + y}, from = {0, 0};
        SIZE size = {w, h};
        BLENDFUNCTION blend = {AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
        UpdateLayeredWindow(which, 0, &to, &size, dc, &from, 0, &blend, ULW_ALPHA);
        SelectObject(dc, old);
        DeleteObject(picture);
        /* Above games that call themselves topmost too. */
        SetWindowPos(which, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW);
    }
    DeleteDC(dc);
}
void yomibento_shell_show(int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels) { show(window, x, y, w, h, pixels); }
void yomibento_shell_move(int32_t x, int32_t y) {
    if (aimed < screen_count) SetWindowPos(window, HWND_TOPMOST, screens[aimed].at.left + x, screens[aimed].at.top + y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE);
}
void yomibento_shell_hide(void) { ShowWindow(window, SW_HIDE); }
void yomibento_shell_mark(int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels) {
    if (w <= 0) { ShowWindow(marker, SW_HIDE); return; }
    show(marker, x, y, w, h, pixels);
    SetWindowPos(marker, window, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
}
void yomibento_shell_pointing(int32_t on) {
    if (pointing == on) return;
    pointing = on;
    SetCursor(on ? hand : arrow);
}

/* Shortcuts */

int32_t yomibento_shell_grab(int32_t which, uint32_t mods, const char *key) {
    UINT m = 0x4000 /* no repeat */, k = 0;
    if (mods & 1) m |= MOD_SHIFT;
    if (mods & 4) m |= MOD_CONTROL;
    if (mods & 8) m |= MOD_ALT;
    if (mods & 64) m |= MOD_WIN;
    if (!strcmp(key, "space") || !strcmp(key, "Space")) k = VK_SPACE;
    else if (!strcmp(key, "Escape")) k = VK_ESCAPE;
    else if ((key[0] == 'F' || key[0] == 'f') && key[1]) { int n = atoi(key + 1); k = n >= 1 && n <= 24 ? VK_F1 + n - 1 : 0; }
    else if (!key[1] && key[0] >= 'a' && key[0] <= 'z') k = key[0] - 32;
    else if (!key[1] && ((key[0] >= '0' && key[0] <= '9') || (key[0] >= 'A' && key[0] <= 'Z'))) k = key[0];
    return k && RegisterHotKey(window, which, m, k);
}
void yomibento_shell_ungrab(int32_t which) { UnregisterHotKey(window, which); }

/* A game keeps the pointer in a cage smaller than the desktop, or hides it. */
int32_t yomibento_shell_pointer_held(void) {
    CURSORINFO c;
    c.cbSize = sizeof c;
    if (GetCursorInfo(&c) && !c.flags) return 1;
    RECT r;
    int w = GetSystemMetrics(SM_CXVIRTUALSCREEN), h = GetSystemMetrics(SM_CYVIRTUALSCREEN);
    return GetClipCursor(&r) && (r.right - r.left) * 2 < w && (r.bottom - r.top) * 2 < h;
}

/* The picture of the screen */

static HANDLE make_file(const char *path) {
    wchar_t name[1024];
    return CreateFileW(wide(path, name, 1024), GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_TEMPORARY, 0);
}

/* Blackens a taskbar in sight: its icons look like letters to the reader. */
static void blank_bars(uint32_t *p, RECT r) {
    static const wchar_t *const names[] = {L"Shell_TrayWnd", L"Shell_SecondaryTrayWnd"};
    for (int i = 0; i < 2; i++)
        for (HWND w = 0; (w = FindWindowExW(0, w, names[i], 0));) {
            RECT b, part;
            if (!IsWindowVisible(w) || !GetWindowRect(w, &b) || !IntersectRect(&part, &b, &r)) continue;
            POINT middle = {(part.left + part.right) / 2, (part.top + part.bottom) / 2};
            if (GetAncestor(WindowFromPoint(middle), GA_ROOT) != w) continue; /* a full-screen game is over it */
            for (LONG y = part.top; y < part.bottom; y++)
                for (LONG x = part.left; x < part.right; x++) p[(size_t)(y - r.top) * (r.right - r.left) + (x - r.left)] = 0xFF000000u;
        }
}

int32_t yomibento_shell_capture(const char *monitor, const char *path, int32_t whole, uint32_t *width, uint32_t *height, char *why, size_t size) {
    look();
    snprintf(why, size, "The screen could not be captured.");
    if (!screen_count) return 0;
    RECT r = screens[find(monitor)].at;
    int w = r.right - r.left, h = r.bottom - r.top;
    BITMAPINFO info = {{sizeof(BITMAPINFOHEADER), w, -h, 1, 32, BI_RGB, 0, 0, 0, 0, 0}, {{0}}};
    void *bits = 0;
    HDC screen = GetDC(0), dc = CreateCompatibleDC(screen);
    HBITMAP picture = CreateDIBSection(dc, &info, DIB_RGB_COLORS, &bits, 0, 0);
    int ok = 0;
    if (picture) {
        HGDIOBJ old = SelectObject(dc, picture);
        ok = BitBlt(dc, 0, 0, w, h, screen, r.left, r.top, SRCCOPY | CAPTUREBLT);
        GdiFlush();
        if (ok) {
            uint32_t *p = bits;
            for (size_t i = 0, n = (size_t)w * h; i < n; i++) p[i] = 0xFF000000u | (p[i] & 0xFF00) | (p[i] >> 16 & 0xFF) | (p[i] & 0xFF) << 16;
            if (!whole) blank_bars(bits, r);
            HANDLE f = make_file(path);
            DWORD wrote = 0, all = (DWORD)w * h * 4;
            ok = f != INVALID_HANDLE_VALUE && WriteFile(f, bits, all, &wrote, 0) && wrote == all;
            if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
            if (!ok) snprintf(why, size, "The picture could not be written to %s.", path);
        }
        SelectObject(dc, old);
        DeleteObject(picture);
    }
    DeleteDC(dc);
    ReleaseDC(0, screen);
    *width = w;
    *height = h;
    return ok;
}

/* Letters */

static HDC pen;
static HFONT font;
static uint32_t font_size;
static wchar_t face[LF_FACESIZE];

static int use_font(const wchar_t *name, uint32_t size) {
    wchar_t got[LF_FACESIZE] = L"";
    if (!pen) pen = CreateCompatibleDC(0);
    HFONT made = CreateFontW(-(int)size, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, OUT_TT_ONLY_PRECIS, 0, ANTIALIASED_QUALITY, 0, name);
    if (!made) return 0;
    SelectObject(pen, made);
    if (font) DeleteObject(font);
    font = made;
    font_size = size;
    /* Windows quietly gives another font for one it lacks. */
    return GetTextFaceW(pen, LF_FACESIZE, got) && !lstrcmpiW(got, name);
}
int32_t yomibento_shell_font(void) {
    static const wchar_t *const names[] = {L"Yu Gothic UI", L"Yu Gothic", L"Meiryo UI", L"Meiryo", L"BIZ UDPGothic", L"MS UI Gothic", L"MS Gothic", L"Noto Sans CJK JP", L"Noto Sans JP"};
    if (font) return 1;
    for (size_t i = 0; i < sizeof names / sizeof *names; i++) {
        WORD glyph[2];
        if (use_font(names[i], 16) && GetGlyphIndicesW(pen, L"あ日", 2, glyph, GGI_MARK_NONEXISTING_GLYPHS) == 2 && glyph[0] != 0xFFFF && glyph[1] != 0xFFFF) {
            lstrcpynW(face, names[i], LF_FACESIZE);
            return 1;
        }
    }
    yomibento_shell_font_free();
    return 0;
}
void yomibento_shell_font_free(void) {
    if (pen) DeleteDC(pen);
    if (font) DeleteObject(font);
    pen = 0;
    font = 0;
    font_size = 0;
}
int32_t yomibento_shell_glyph(uint32_t code, uint32_t size, int32_t n[5], uint8_t *alpha, size_t room) {
    static const MAT2 same = {{0, 1}, {0, 0}, {0, 0}, {0, 1}};
    GLYPHMETRICS g;
    memset(n, 0, 5 * sizeof *n);
    /* GetGlyphOutline knows one UTF-16 unit. */
    if (code > 0xFFFF || !yomibento_shell_font() || (font_size != size && !use_font(face, size))) return 0;
    DWORD need = GetGlyphOutlineW(pen, code, GGO_GRAY8_BITMAP, &g, 0, 0, &same);
    if (need == GDI_ERROR) return 0;
    n[4] = g.gmCellIncX;
    if (!need) return 1;
    int w = (int)g.gmBlackBoxX, h = (int)g.gmBlackBoxY, pitch = (w + 3) & ~3;
    uint8_t *bits = malloc(need);
    if (bits && (size_t)w * h <= room && GetGlyphOutlineW(pen, code, GGO_GRAY8_BITMAP, &g, need, bits, &same) != GDI_ERROR) {
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            int v = bits[y * pitch + x] * 255 / 64;
            alpha[y * w + x] = (uint8_t)(v > 255 ? 255 : v);
        }
        n[0] = w;
        n[1] = h;
        n[2] = g.gmptGlyphOrigin.x;
        n[3] = g.gmptGlyphOrigin.y;
    }
    free(bits);
    return 1;
}

/* Other processes */

static int start(wchar_t *line, HANDLE in, HANDLE out, HANDLE *process) {
    STARTUPINFOEXW s;
    memset(&s, 0, sizeof s);
    s.StartupInfo.cb = sizeof s;
    s.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    s.StartupInfo.hStdInput = in;
    s.StartupInfo.hStdOutput = out ? out : in;
    /* The child gets these two and nothing else of ours. */
    HANDLE give[2] = {in, out};
    SIZE_T size = 0;
    InitializeProcThreadAttributeList(0, 1, 0, &size);
    s.lpAttributeList = malloc(size);
    if (!s.lpAttributeList) return 0;
    PROCESS_INFORMATION p = {0};
    int ok = InitializeProcThreadAttributeList(s.lpAttributeList, 1, 0, &size) &&
             UpdateProcThreadAttribute(s.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, give, (out ? 2 : 1) * sizeof(HANDLE), 0, 0) &&
             CreateProcessW(0, line, 0, 0, TRUE, CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, 0, 0, &s.StartupInfo, &p);
    DeleteProcThreadAttributeList(s.lpAttributeList);
    free(s.lpAttributeList);
    if (!ok) return 0;
    CloseHandle(p.hThread);
    *process = p.hProcess;
    return 1;
}
/* A pipe whose one end a child may have. */
static int make_pipe(HANDLE *read, HANDLE *write, int child_reads) {
    SECURITY_ATTRIBUTES a = {sizeof a, 0, TRUE};
    if (!CreatePipe(read, write, &a, 0)) return 0;
    SetHandleInformation(child_reads ? *write : *read, HANDLE_FLAG_INHERIT, 0);
    return 1;
}
static void shut(HANDLE *h) { if (*h) CloseHandle(*h); *h = 0; }
static wchar_t *myself(const wchar_t *more, wchar_t *line, size_t size) {
    wchar_t me[1024];
    GetModuleFileNameW(0, me, 1024);
    _snwprintf(line, size, L"\"%ls\" %ls", me, more);
    line[size - 1] = 0;
    return line;
}

static HANDLE worker, to_worker, listener;
typedef struct { HANDLE from; CRITICAL_SECTION lock; uint8_t *data; size_t size, room; int gone, told; } Inbox;
static Inbox inbox;

static DWORD WINAPI listen_to_worker(void *unused) {
    uint8_t part[16384];
    DWORD n;
    (void)unused;
    for (;;) {
        int ok = ReadFile(inbox.from, part, sizeof part, &n, 0) && n;
        EnterCriticalSection(&inbox.lock);
        if (ok && inbox.size + n > inbox.room) {
            uint8_t *more = realloc(inbox.data, (inbox.size + n) * 2);
            if (more) { inbox.data = more; inbox.room = (inbox.size + n) * 2; } else ok = 0;
        }
        if (ok) { memcpy(inbox.data + inbox.size, part, n); inbox.size += n; } else inbox.gone = 1;
        if (!inbox.told) { inbox.told = 1; PostMessageW(window, WORKER, 0, 0); }
        LeaveCriticalSection(&inbox.lock);
        if (!ok) return 0;
    }
}

int32_t yomibento_shell_worker_start(const char *command) {
    wchar_t line[2048], given[1024];
    HANDLE in = 0, out = 0;
    yomibento_shell_worker_stop();
    if (command[0]) _snwprintf(line, 4096, L"cmd.exe /d /s /c \"%ls\"", wide(command, given, 1024));
    else myself(L"worker", line, 2048);
    line[2047] = 0;
    memset(&inbox, 0, sizeof inbox);
    if (!make_pipe(&in, &to_worker, 1) || !make_pipe(&inbox.from, &out, 0) || !start(line, in, out, &worker)) {
        shut(&in), shut(&out), shut(&to_worker), shut(&inbox.from);
        return 0;
    }
    shut(&in), shut(&out);
    InitializeCriticalSection(&inbox.lock);
    listener = CreateThread(0, 0, listen_to_worker, 0, 0, 0);
    return 1;
}
int32_t yomibento_shell_worker_write(const uint8_t *data, size_t size) {
    DWORD wrote = 0;
    return to_worker && WriteFile(to_worker, data, (DWORD)size, &wrote, 0) && wrote == size;
}
int64_t yomibento_shell_worker_read(uint8_t *out, size_t size) {
    if (!listener) return -1;
    EnterCriticalSection(&inbox.lock);
    size_t n = inbox.size < size ? inbox.size : size;
    int64_t answer = n ? (int64_t)n : inbox.gone ? -1 : 0;
    if (n) {
        memcpy(out, inbox.data, n);
        memmove(inbox.data, inbox.data + n, inbox.size - n);
        inbox.size -= n;
    }
    inbox.told = inbox.size || (n && inbox.gone);
    if (inbox.told) PostMessageW(window, WORKER, 0, 0);
    LeaveCriticalSection(&inbox.lock);
    if (answer < 0) yomibento_shell_worker_stop();
    return answer;
}
void yomibento_shell_worker_stop(void) {
    shut(&to_worker);
    if (worker && WaitForSingleObject(worker, 0) != WAIT_OBJECT_0) TerminateProcess(worker, 1);
    if (listener) {
        CancelSynchronousIo(listener);
        WaitForSingleObject(listener, 2000);
        shut(&listener);
        DeleteCriticalSection(&inbox.lock);
        free(inbox.data);
        inbox.data = 0;
    }
    shut(&inbox.from);
    shut(&worker);
}

/* Holding a game still */

typedef LONG(NTAPI *OnProcess)(HANDLE);
static HANDLE held, leash, guard;
static DWORD held_until;

static LONG on_process(const char *what, HANDLE p) {
    OnProcess f = (OnProcess)(void *)GetProcAddress(GetModuleHandleW(L"ntdll"), what);
    return f ? f(p) : -1;
}
int32_t yomibento_shell_freeze(uint32_t pid) {
    wchar_t line[1200], more[32];
    HANDLE in = 0;
    if (held) return 1;
    held = OpenProcess(PROCESS_SUSPEND_RESUME | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!held) return 0;
    _snwprintf(more, 32, L"guard %lu", (unsigned long)pid);
    /* The guard first: from here on somebody wakes the game whatever happens to us. */
    int ok = make_pipe(&in, &leash, 1) && start(myself(more, line, 1200), in, 0, &guard);
    shut(&in);
    if (!ok || on_process("NtSuspendProcess", held) < 0) {
        shut(&leash), shut(&guard), shut(&held);
        return 0;
    }
    held_until = GetTickCount() + LIMIT_MS;
    return 1;
}
int32_t yomibento_shell_frozen(void) {
    if (held && ((LONG)(GetTickCount() - held_until) >= 0 || WaitForSingleObject(guard, 0) == WAIT_OBJECT_0)) yomibento_shell_thaw();
    return held != 0;
}
void yomibento_shell_thaw(void) {
    DWORD n;
    if (!held) return;
    on_process("NtResumeProcess", held);
    /* Tells the guard that its work is done. */
    if (leash) WriteFile(leash, "x", 1, &n, 0);
    shut(&leash), shut(&guard), shut(&held);
}
int32_t yomibento_shell_guard(uint32_t pid) {
    HANDLE p = OpenProcess(PROCESS_SUSPEND_RESUME, FALSE, pid), in = GetStdHandle(STD_INPUT_HANDLE);
    DWORD until = GetTickCount() + LIMIT_MS + 5000, there = 0;
    if (!p) return 1;
    while ((LONG)(GetTickCount() - until) < 0 && PeekNamedPipe(in, 0, 0, 0, &there, 0)) {
        if (there) return 0;
        Sleep(200);
    }
    on_process("NtResumeProcess", p);
    return 0;
}

/* Files and other programs */

int32_t yomibento_shell_append(const char *path, const uint8_t *data, size_t size) {
    wchar_t name[1024];
    /* Study takes the file away by renaming it, so it may do that while we write. */
    HANDLE f = CreateFileW(wide(path, name, 1024), GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, 0, OPEN_ALWAYS, 0, 0);
    if (f == INVALID_HANDLE_VALUE) return 0;
    LARGE_INTEGER end = {.QuadPart = 0}, before;
    DWORD wrote = 0;
    SetFilePointerEx(f, end, &before, FILE_END);
    int ok = WriteFile(f, data, (DWORD)size, &wrote, 0) && wrote == size;
    if (!ok && wrote) { SetFilePointerEx(f, before, 0, FILE_BEGIN); SetEndOfFile(f); }
    CloseHandle(f);
    return ok;
}
int32_t yomibento_shell_open_study(void) {
    wchar_t link[1024];
    ExpandEnvironmentStringsW(L"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Ukiwa Study.lnk", link, 1024);
    return GetFileAttributesW(link) != INVALID_FILE_ATTRIBUTES && (INT_PTR)ShellExecuteW(0, L"open", link, 0, 0, SW_SHOWNORMAL) > 32;
}
int32_t yomibento_shell_say(const char *data, const char *text) {
    wchar_t folder[1024], word[1024], line[4096];
    STARTUPINFOW s = {.cb = sizeof s};
    PROCESS_INFORMATION p = {0};
    /* Read from the screen, so nothing that means something on a command line. */
    if (strpbrk(text, "\"\\\r\n")) return 0;
    _snwprintf(line, 4096, L"\"%ls\\venv\\Scripts\\pythonw.exe\" -m yomibento say \"%ls\"", wide(data, folder, 1024), wide(text, word, 256));
    line[2047] = 0;
    if (!CreateProcessW(0, line, 0, 0, FALSE, CREATE_NO_WINDOW, 0, 0, &s, &p)) return 0;
    CloseHandle(p.hThread), CloseHandle(p.hProcess);
    return 1;
}
int32_t yomibento_shell_copy(const char *text) {
    int n = MultiByteToWideChar(CP_UTF8, 0, text, -1, 0, 0), open = 0, lines = 0;
    HGLOBAL held;
    wchar_t *given, *at;
    if (n <= 0) return 0;
    wchar_t *plain = malloc((size_t)n * sizeof(wchar_t));
    if (!plain) return 0;
    MultiByteToWideChar(CP_UTF8, 0, text, -1, plain, n);
    /* Older programs know a new line only as two characters. */
    for (int i = 0; i < n; i++) lines += plain[i] == L'\n' && (!i || plain[i - 1] != L'\r');
    held = GlobalAlloc(GMEM_MOVEABLE, ((size_t)n + (size_t)lines) * sizeof(wchar_t));
    at = given = held ? GlobalLock(held) : 0;
    if (given) {
        for (int i = 0; i < n; i++) {
            if (plain[i] == L'\n' && (!i || plain[i - 1] != L'\r')) *at++ = L'\r';
            *at++ = plain[i];
        }
        GlobalUnlock(held);
        /* Another program may be busy with it for a moment. */
        for (int i = 0; i < 10 && !(open = OpenClipboard(window)); i++) Sleep(10);
    }
    free(plain);
    int done = open && EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, held);
    if (open) CloseClipboard();
    /* Taken, it belongs to the system. */
    if (held && !done) GlobalFree(held);
    return done;
}
int32_t yomibento_shell_startup(int32_t on) {
    static const wchar_t *run = L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
    /* Where Task Manager notes what it switched off: an odd first byte. */
    static const wchar_t *approved = L"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run";
    if (on < 0) {
        BYTE state[64];
        DWORD size = sizeof state;
        if (RegGetValueW(HKEY_CURRENT_USER, run, L"Yomibento", RRF_RT_REG_SZ, 0, 0, 0) != ERROR_SUCCESS) return 0;
        return RegGetValueW(HKEY_CURRENT_USER, approved, L"Yomibento", RRF_RT_REG_BINARY, 0, state, &size) != ERROR_SUCCESS || !(state[0] & 1);
    }
    if (!on) {
        LSTATUS done = RegDeleteKeyValueW(HKEY_CURRENT_USER, run, L"Yomibento");
        return done == ERROR_SUCCESS || done == ERROR_FILE_NOT_FOUND;
    }
    wchar_t me[1024], line[1100];
    DWORD n = GetModuleFileNameW(0, me, 1024);
    if (!n || n == 1024) return 0;
    _snwprintf(line, 1100, L"\"%ls\" background", me);
    RegDeleteKeyValueW(HKEY_CURRENT_USER, approved, L"Yomibento");
    return RegSetKeyValueW(HKEY_CURRENT_USER, run, L"Yomibento", REG_SZ, line, (DWORD)((wcslen(line) + 1) * sizeof(wchar_t))) == ERROR_SUCCESS;
}
void yomibento_shell_alert(const char *text) {
    wchar_t say[1024];
    MessageBoxW(0, wide(text, say, 1024), L"Ukiwa", MB_OK | MB_ICONINFORMATION);
}
