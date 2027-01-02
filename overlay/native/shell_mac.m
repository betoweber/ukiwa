/* The strip on macOS 15 and later: a panel that never becomes the active app, Carbon's hot keys,
 * ScreenCaptureKit and Core Text. See shell.h. */
#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>
#import <CoreText/CoreText.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "shell.h"

extern char **environ;
enum { LINE = 96, LIMIT_SECONDS = 5 * 60 };

static NSMutableArray<NSString *> *queue;
static NSPanel *panel, *marker;
static NSScreen *aimed;
static NSCursor *cursor;
static EventHotKeyRef hot[4];
static int door = -1;
static dispatch_source_t door_source;

static int64_t put(char *out, size_t size, const char *text) {
    size_t n = strlen(text);
    if (n > size) n = size;
    memcpy(out, text, n);
    return (int64_t)n;
}
static void wake(void) {
    [NSApp postEvent:[NSEvent otherEventWithType:NSEventTypeApplicationDefined location:NSZeroPoint modifierFlags:0 timestamp:0
                                    windowNumber:0 context:nil subtype:0 data1:0 data2:0] atStart:NO];
}
static void tell(NSString *line) {
    if ([line hasPrefix:@"move"] && [queue.lastObject hasPrefix:@"move"]) [queue removeLastObject];
    if (queue.count < 64) [queue addObject:line];
    wake();
}

/* Where a screen lies among the others, in pixels from the top left. Their pixels differ in size, so
 * the screens are spread out until none covers another. */
static NSPoint corner(NSScreen *s) {
    CGFloat most = 1;
    for (NSScreen *o in NSScreen.screens) most = MAX(most, o.backingScaleFactor);
    return NSMakePoint(s.frame.origin.x * most, (NSMaxY(NSScreen.screens.firstObject.frame) - NSMaxY(s.frame)) * most);
}

/* The strip's one view: its picture, and the mouse over it in pixels from the top left. */
@interface YomibentoStrip : NSView
@property CGImageRef picture;
@end
@implementation YomibentoStrip
- (BOOL)isFlipped { return YES; }
- (BOOL)acceptsFirstMouse:(NSEvent *)e { return YES; }
- (BOOL)acceptsFirstResponder { return YES; }
- (void)drawRect:(NSRect)r {
    if (!self.picture) return;
    CGContextRef c = NSGraphicsContext.currentContext.CGContext;
    CGContextSaveGState(c);
    CGContextTranslateCTM(c, 0, self.bounds.size.height);
    CGContextScaleCTM(c, 1, -1);
    CGContextSetInterpolationQuality(c, kCGInterpolationNone);
    CGContextSetBlendMode(c, kCGBlendModeCopy);
    CGContextDrawImage(c, self.bounds, self.picture);
    CGContextRestoreGState(c);
}
- (NSPoint)place:(NSEvent *)e {
    NSPoint p = [self convertPoint:e.locationInWindow fromView:nil];
    CGFloat s = aimed.backingScaleFactor;
    return NSMakePoint(p.x * s, p.y * s);
}
- (NSPoint)desk {
    NSPoint p = NSEvent.mouseLocation;
    NSScreen *on = aimed;
    for (NSScreen *s in NSScreen.screens) if (NSMouseInRect(p, s.frame, NO)) on = s;
    CGFloat by = on.backingScaleFactor;
    NSPoint c = corner(on);
    return NSMakePoint(c.x + (p.x - on.frame.origin.x) * by, c.y + (NSMaxY(on.frame) - p.y) * by);
}
- (void)mouseDown:(NSEvent *)e {
    NSPoint p = [self place:e], d = [self desk];
    tell([NSString stringWithFormat:@"button 1 %d %d %d %d", (int)p.x, (int)p.y, (int)d.x, (int)d.y]);
}
- (void)mouseUp:(NSEvent *)e { tell(@"up"); }
- (void)mouseDragged:(NSEvent *)e { [self mouseMoved:e]; }
- (void)mouseMoved:(NSEvent *)e {
    NSPoint p = [self place:e], d = [self desk];
    [cursor set];
    tell([NSString stringWithFormat:@"move %d %d %d %d", (int)p.x, (int)p.y, (int)d.x, (int)d.y]);
}
- (void)mouseExited:(NSEvent *)e { tell(@"left"); }
- (void)scrollWheel:(NSEvent *)e {
    static CGFloat rest;
    rest += e.hasPreciseScrollingDeltas ? e.scrollingDeltaY / 24 : e.scrollingDeltaY;
    while (rest >= 1) { tell(@"button 4 0 0 0 0"); rest -= 1; }
    while (rest <= -1) { tell(@"button 5 0 0 0 0"); rest += 1; }
}
- (void)updateTrackingAreas {
    [super updateTrackingAreas];
    for (NSTrackingArea *a in self.trackingAreas.copy) [self removeTrackingArea:a];
    [self addTrackingArea:[[NSTrackingArea alloc] initWithRect:self.bounds options:NSTrackingMouseMoved | NSTrackingMouseEnteredAndExited | NSTrackingActiveAlways | NSTrackingInVisibleRect owner:self userInfo:nil]];
}
@end

@interface YomibentoPanel : NSPanel
@end
@implementation YomibentoPanel
- (BOOL)canBecomeKeyWindow { return NO; }
- (BOOL)canBecomeMainWindow { return NO; }
- (NSRect)constrainFrameRect:(NSRect)r toScreen:(NSScreen *)s { return r; }
@end

@interface YomibentoDelegate : NSObject <NSApplicationDelegate>
@end
@implementation YomibentoDelegate
/* Opening the app again while it runs. */
- (BOOL)applicationShouldHandleReopen:(NSApplication *)a hasVisibleWindows:(BOOL)v { tell(@"command hello"); return NO; }
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)a { tell(@"command quit"); return NSTerminateCancel; }
@end
static YomibentoDelegate *delegate;

/* Commands from a second start */

static struct sockaddr_un address(void) {
    struct sockaddr_un a = {.sun_family = AF_UNIX};
    snprintf(a.sun_path, sizeof a.sun_path, "%syomibento.sock", NSTemporaryDirectory().fileSystemRepresentation);
    return a;
}
int32_t yomibento_shell_tell(const char *command) {
    struct sockaddr_un a = address();
    int s = socket(AF_UNIX, SOCK_STREAM, 0), ok = 0, on = 1;
    if (s < 0) return 0;
    setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
    if (!connect(s, (struct sockaddr *)&a, sizeof a)) ok = write(s, command, strlen(command)) > 0;
    close(s);
    return ok;
}
static void visitor(void) {
    char text[33] = "";
    int s = accept(door, 0, 0);
    if (s < 0) return;
    struct timeval wait = {0, 200000};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &wait, sizeof wait);
    ssize_t n = read(s, text, 32);
    close(s);
    if (n > 0) tell([NSString stringWithFormat:@"command %s", strtok(text, "\r\n ") ?: ""]);
}

static OSStatus on_hot(EventHandlerCallRef next, EventRef e, void *unused) {
    EventHotKeyID id;
    if (GetEventParameter(e, kEventParamDirectObject, typeEventHotKeyID, 0, sizeof id, 0, &id)) return eventNotHandledErr;
    tell([NSString stringWithFormat:@"key %u", (unsigned)id.id]);
    return noErr;
}

static NSPanel *make_panel(void) {
    NSPanel *p = [[YomibentoPanel alloc] initWithContentRect:NSMakeRect(0, 0, 1, 1) styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
                                                   backing:NSBackingStoreBuffered defer:NO];
    p.opaque = NO;
    p.backgroundColor = NSColor.clearColor;
    p.hasShadow = NO;
    p.hidesOnDeactivate = NO;
    p.releasedWhenClosed = NO;
    p.animationBehavior = NSWindowAnimationBehaviorNone;
    /* Over full screen games, on whichever space they are. */
    p.level = CGShieldingWindowLevel();
    p.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary |
                           NSWindowCollectionBehaviorStationary | NSWindowCollectionBehaviorIgnoresCycle;
    p.contentView = [YomibentoStrip new];
    return p;
}

int32_t yomibento_shell_open(void) {
    @autoreleasepool {
        struct sockaddr_un a = address();
        signal(SIGPIPE, SIG_IGN);
        /* The lock goes with the process, however it ends. */
        int lock = open([NSTemporaryDirectory() stringByAppendingString:@"yomibento.lock"].fileSystemRepresentation, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
        if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB)) return 0;
        unlink(a.sun_path);
        door = socket(AF_UNIX, SOCK_STREAM, 0);
        fcntl(door, F_SETFD, FD_CLOEXEC);
        if (bind(door, (struct sockaddr *)&a, sizeof a) || listen(door, 4)) return 0;
        chmod(a.sun_path, 0600);
        queue = [NSMutableArray new];
        [NSApplication sharedApplication];
        delegate = [YomibentoDelegate new];
        NSApp.delegate = delegate;
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [NSApp finishLaunching];
        cursor = NSCursor.arrowCursor;
        aimed = NSScreen.screens.firstObject;
        marker = make_panel();
        marker.ignoresMouseEvents = YES;
        panel = make_panel();
        panel.title = @"Ukiwa";
        door_source = dispatch_source_create(DISPATCH_SOURCE_TYPE_READ, door, 0, dispatch_get_main_queue());
        dispatch_source_set_event_handler(door_source, ^{ visitor(); });
        dispatch_resume(door_source);
        EventTypeSpec pressed = {kEventClassKeyboard, kEventHotKeyPressed};
        InstallEventHandler(GetEventDispatcherTarget(), on_hot, 1, &pressed, 0, 0);
        return aimed != nil;
    }
}

int64_t yomibento_shell_wait(int32_t ms, char *out, size_t size) {
    @autoreleasepool {
        NSDate *until = ms < 0 ? NSDate.distantFuture : [NSDate dateWithTimeIntervalSinceNow:ms / 1000.0];
        for (;;) {
            NSEvent *e;
            while ((e = [NSApp nextEventMatchingMask:NSEventMaskAny untilDate:queue.count ? NSDate.distantPast : until inMode:NSDefaultRunLoopMode dequeue:YES]))
                if (e.type != NSEventTypeApplicationDefined) [NSApp sendEvent:e];
                else if (queue.count) break;
            if (queue.count) {
                NSString *line = queue.firstObject;
                [queue removeObjectAtIndex:0];
                return put(out, size, line.UTF8String);
            }
            if (until.timeIntervalSinceNow <= 0) return 0;
        }
    }
}

/* Monitors */

static CGDirectDisplayID display_of(NSScreen *s) { return [s.deviceDescription[@"NSScreenNumber"] unsignedIntValue]; }
/* "Display 1", or its model name with a number when two are alike. */
static NSString *name_of(NSScreen *s) {
    int same = 0, me = 0;
    for (NSScreen *o in NSScreen.screens) if ([o.localizedName isEqual:s.localizedName]) { same++; if (o == s) me = same; }
    return same > 1 ? [NSString stringWithFormat:@"%@ %d", s.localizedName, me] : s.localizedName;
}
static NSScreen *find(const char *name) {
    for (NSScreen *s in NSScreen.screens) if ([name_of(s) isEqual:@(name)]) return s;
    return NSScreen.screens.firstObject;
}
int64_t yomibento_shell_monitors(char *out, size_t size) {
    @autoreleasepool {
        NSMutableString *all = [NSMutableString new];
        for (NSScreen *s in NSScreen.screens) {
            CGFloat by = s.backingScaleFactor;
            /* As large as text is elsewhere: twice on a sharp screen, more on a tall one. */
            CGFloat tall = MAX(1, MIN(3, MIN(s.frame.size.width, s.frame.size.height) / 1080));
            [all appendFormat:@"%@\t%d\t%d\t%d\t%d\t%d\n", name_of(s), (int)corner(s).x, (int)corner(s).y, (int)(s.frame.size.width * by), (int)(s.frame.size.height * by), (int)(by * tall * 100)];
        }
        return put(out, size, all.UTF8String);
    }
}
void yomibento_shell_aim(const char *monitor) { @autoreleasepool { aimed = find(monitor); } }

int64_t yomibento_shell_programs(char *out, size_t size) {
    @autoreleasepool {
        NSMutableString *all = [NSMutableString string];
        for (NSRunningApplication *app in NSWorkspace.sharedWorkspace.runningApplications) {
            if (app.activationPolicy != NSApplicationActivationPolicyRegular || app.processIdentifier == getpid()) continue;
            [all appendFormat:@"%d\t\t0\t%@\t0 0 0 0\t%@\n", app.processIdentifier, app.executableURL.path ?: @"", app.localizedName ?: @""];
        }
        return put(out, size, all.UTF8String);
    }
}

int64_t yomibento_shell_front(char *out, size_t size) {
    @autoreleasepool {
        NSRunningApplication *app = NSWorkspace.sharedWorkspace.frontmostApplication;
        if (!app || app.processIdentifier == getpid()) return 0;
        NSScreen *on = NSScreen.mainScreen ?: NSScreen.screens.firstObject;
        BOOL covers = NO;
        CGRect at = CGRectMake(0, 0, 1, 1);
        CFArrayRef list = CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID);
        for (NSDictionary *w in (__bridge NSArray *)list) {
            if ([w[(id)kCGWindowOwnerPID] intValue] != app.processIdentifier) continue;
            CGRect r;
            if (!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r) || r.size.width < 100 || r.size.height < 100) continue;
            CGFloat most = 0;
            for (NSScreen *s in NSScreen.screens) {
                CGRect m = CGDisplayBounds(display_of(s)), part = CGRectIntersection(m, r);
                CGFloat area = CGRectIsNull(part) ? 0 : part.size.width * part.size.height;
                if (area <= most) continue;
                most = area;
                on = s;
                covers = CGRectContainsRect(CGRectInset(r, -1, -1), m);
                at = CGRectMake((r.origin.x - m.origin.x) / m.size.width, (r.origin.y - m.origin.y) / m.size.height, r.size.width / m.size.width, r.size.height / m.size.height);
            }
            break;
        }
        if (list) CFRelease(list);
        NSString *name = app.executableURL.path ?: @"";
        CGRect whole = CGDisplayBounds(display_of(on));
        CGEventRef now = CGEventCreate(NULL);
        CGPoint p = now ? CGEventGetLocation(now) : CGPointMake(whole.origin.x - 1, whole.origin.y - 1);
        if (now) CFRelease(now);
        return put(out, size, [NSString stringWithFormat:@"%d\t%@\t%d\t%@\t%d %d %d %d %d %d\t%@", app.processIdentifier, name_of(on), covers, name,
                         (int)(at.origin.x * 10000), (int)(at.origin.y * 10000), (int)(at.size.width * 10000), (int)(at.size.height * 10000),
                         (int)floor((p.x - whole.origin.x) / whole.size.width * 10000), (int)floor((p.y - whole.origin.y) / whole.size.height * 10000), app.localizedName ?: @""].UTF8String);
    }
}

int64_t yomibento_shell_details(uint32_t pid, char *out, size_t size) {
    int what[3] = {CTL_KERN, KERN_PROCARGS2, (int)pid}, count = 0;
    size_t n = 1 << 20, at = 0;
    char *all = malloc(n);
    /* How many arguments, the file, NULs, and then the arguments and the environment, each with a NUL. */
    if (all && !sysctl(what, 3, all, &n, 0, 0) && n > sizeof count) {
        memcpy(&count, all, sizeof count);
        size_t i = sizeof count;
        while (i < n && all[i]) i++;
        while (i < n && !all[i]) i++;
        for (int k = 0; i < n && (k < count || all[i]); k++) {
            size_t long_ = strnlen(all + i, n - i);
            if (at + long_ + 2 > size) break;
            if (k) out[at++] = k == count ? '\f' : '\n';
            for (size_t c = 0; c < long_; c++) out[at++] = (unsigned char)all[i + c] < 32 ? ' ' : all[i + c];
            i += long_ + 1;
        }
    }
    free(all);
    return (int64_t)at;
}

/* The strip */

static void drop(void *info, const void *data, size_t size) { free((void *)data); }

static void show(NSPanel *panel, int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels) {
    @autoreleasepool {
        size_t size = (size_t)w * h * 4;
        void *copy = malloc(size);
        if (!copy || !aimed) { free(copy); return; }
        memcpy(copy, pixels, size);
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGDataProviderRef from = CGDataProviderCreateWithData(0, copy, size, drop);
        CGImageRef image = CGImageCreate(w, h, 8, 32, (size_t)w * 4, space, kCGBitmapByteOrder32Little | (CGBitmapInfo)kCGImageAlphaPremultipliedFirst, from, 0, false, kCGRenderingIntentDefault);
        CGDataProviderRelease(from);
        CGColorSpaceRelease(space);
        YomibentoStrip *view = (YomibentoStrip *)panel.contentView;
        if (view.picture) CGImageRelease(view.picture);
        view.picture = image;
        CGFloat by = aimed.backingScaleFactor;
        NSRect s = aimed.frame;
        [panel setFrame:NSMakeRect(s.origin.x + x / by, NSMaxY(s) - (y + h) / by, w / by, h / by) display:NO];
        view.needsDisplay = YES;
        [panel displayIfNeeded];
        [panel orderFrontRegardless];
    }
}
static void hide(NSPanel *panel) {
    @autoreleasepool {
        [panel orderOut:nil];
        YomibentoStrip *view = (YomibentoStrip *)panel.contentView;
        if (view.picture) CGImageRelease(view.picture);
        view.picture = 0;
    }
}
void yomibento_shell_show(int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels) { show(panel, x, y, w, h, pixels); }
void yomibento_shell_hide(void) { hide(panel); }
void yomibento_shell_move(int32_t x, int32_t y) {
    @autoreleasepool {
        CGFloat by = aimed.backingScaleFactor;
        NSRect s = aimed.frame;
        [panel setFrameOrigin:NSMakePoint(s.origin.x + x / by, NSMaxY(s) - y / by - panel.frame.size.height)];
    }
}
void yomibento_shell_mark(int32_t x, int32_t y, int32_t w, int32_t h, const uint32_t *pixels) {
    if (w <= 0) { hide(marker); return; }
    show(marker, x, y, w, h, pixels);
    if (panel.visible) [panel orderFrontRegardless];
}
void yomibento_shell_pointing(int32_t hand) {
    cursor = hand ? NSCursor.pointingHandCursor : NSCursor.arrowCursor;
    [cursor set];
}

/* Shortcuts */

int32_t yomibento_shell_grab(int32_t which, uint32_t mods, const char *key) {
    static const unsigned short letters[] = {kVK_ANSI_A, kVK_ANSI_B, kVK_ANSI_C, kVK_ANSI_D, kVK_ANSI_E, kVK_ANSI_F, kVK_ANSI_G, kVK_ANSI_H, kVK_ANSI_I,
        kVK_ANSI_J, kVK_ANSI_K, kVK_ANSI_L, kVK_ANSI_M, kVK_ANSI_N, kVK_ANSI_O, kVK_ANSI_P, kVK_ANSI_Q, kVK_ANSI_R, kVK_ANSI_S, kVK_ANSI_T, kVK_ANSI_U,
        kVK_ANSI_V, kVK_ANSI_W, kVK_ANSI_X, kVK_ANSI_Y, kVK_ANSI_Z};
    static const unsigned short digits[] = {kVK_ANSI_0, kVK_ANSI_1, kVK_ANSI_2, kVK_ANSI_3, kVK_ANSI_4, kVK_ANSI_5, kVK_ANSI_6, kVK_ANSI_7, kVK_ANSI_8, kVK_ANSI_9};
    static const unsigned short functions[] = {kVK_F1, kVK_F2, kVK_F3, kVK_F4, kVK_F5, kVK_F6, kVK_F7, kVK_F8, kVK_F9, kVK_F10, kVK_F11, kVK_F12};
    char c = key[0] >= 'A' && key[0] <= 'Z' ? key[0] + 32 : key[0];
    int code = -1, n = atoi(key + (key[0] ? 1 : 0));
    if (!strcasecmp(key, "space")) code = kVK_Space;
    else if (!strcasecmp(key, "escape")) code = kVK_Escape;
    else if (c == 'f' && n >= 1 && n <= 12) code = functions[n - 1];
    else if (!key[1] && c >= 'a' && c <= 'z') code = letters[c - 'a'];
    else if (!key[1] && c >= '0' && c <= '9') code = digits[c - '0'];
    if (code < 0 || which < 0 || which > 3 || hot[which]) return 0;
    UInt32 m = (mods & 1 ? shiftKey : 0) | (mods & 4 ? controlKey : 0) | (mods & 8 ? optionKey : 0) | (mods & 64 ? cmdKey : 0);
    EventHotKeyID id = {'NHGO', (UInt32)which};
    return RegisterEventHotKey(code, m, id, GetEventDispatcherTarget(), 0, &hot[which]) == noErr;
}
void yomibento_shell_ungrab(int32_t which) {
    if (which >= 0 && which < 4 && hot[which]) { UnregisterEventHotKey(hot[which]); hot[which] = 0; }
}
int32_t yomibento_shell_pointer_held(void) { return !CGCursorIsVisible(); }

/* The picture of the screen */

/* Waits for a callback on another thread, with an end. */
static BOOL arrives(dispatch_semaphore_t s, int seconds) { return !dispatch_semaphore_wait(s, dispatch_time(DISPATCH_TIME_NOW, seconds * NSEC_PER_SEC)); }

int32_t yomibento_shell_capture(const char *monitor, const char *path, int32_t whole, uint32_t *width, uint32_t *height, char *why, size_t size) {
    @autoreleasepool {
        (void)whole; /* The picture has no Dock either way. */
        if (!CGPreflightScreenCaptureAccess()) {
            CGRequestScreenCaptureAccess();
            snprintf(why, size, "macOS has to allow this first: System Settings, Privacy & Security, Screen & System Audio Recording, Ukiwa. Then open it again.");
            return 0;
        }
        snprintf(why, size, "The screen could not be captured.");
        NSScreen *screen = find(monitor);
        CGDirectDisplayID id = display_of(screen);
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        __block SCShareableContent *content = nil;
        [SCShareableContent getShareableContentExcludingDesktopWindows:NO onScreenWindowsOnly:YES completionHandler:^(SCShareableContent *c, NSError *e) {
            content = c;
            dispatch_semaphore_signal(done);
        }];
        if (!arrives(done, 5) || !content) return 0;
        SCDisplay *display = nil;
        for (SCDisplay *d in content.displays) if (d.displayID == id) display = d;
        if (!display) return 0;
        NSMutableArray *ours = [NSMutableArray new];
        for (SCRunningApplication *a in content.applications) if (a.processID == getpid() || [a.bundleIdentifier isEqualToString:@"com.apple.dock"]) [ours addObject:a]; /* the Dock's icons look like letters to the reader */
        SCContentFilter *filter = [[SCContentFilter alloc] initWithDisplay:display excludingApplications:ours exceptingWindows:@[]];
        SCStreamConfiguration *how = [SCStreamConfiguration new];
        how.width = (size_t)(screen.frame.size.width * screen.backingScaleFactor);
        how.height = (size_t)(screen.frame.size.height * screen.backingScaleFactor);
        how.showsCursor = NO;
        __block CGImageRef image = 0;
        [SCScreenshotManager captureImageWithFilter:filter configuration:how completionHandler:^(CGImageRef i, NSError *e) {
            if (i) image = CGImageRetain(i);
            dispatch_semaphore_signal(done);
        }];
        if (!arrives(done, 5) || !image) return 0;
        size_t w = CGImageGetWidth(image), h = CGImageGetHeight(image), all = w * h * 4;
        uint8_t *pixels = malloc(all);
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef c = pixels ? CGBitmapContextCreate(pixels, w, h, 8, w * 4, space, (CGBitmapInfo)kCGImageAlphaNoneSkipLast) : 0;
        int ok = c != 0;
        if (ok) {
            CGContextDrawImage(c, CGRectMake(0, 0, w, h), image);
            CGContextRelease(c);
            int f = open(path, O_CREAT | O_TRUNC | O_WRONLY | O_CLOEXEC, 0600);
            size_t at = 0;
            while (f >= 0 && at < all) {
                ssize_t n = write(f, pixels + at, all - at);
                if (n <= 0) break;
                at += n;
            }
            if (f >= 0) close(f);
            ok = at == all;
            if (!ok) snprintf(why, size, "The picture could not be written to %s.", path);
        }
        CGColorSpaceRelease(space);
        CGImageRelease(image);
        free(pixels);
        *width = (uint32_t)w;
        *height = (uint32_t)h;
        return ok;
    }
}

/* Letters */

static CTFontRef font;
static uint32_t font_size;

int32_t yomibento_shell_font(void) {
    if (!font) {
        /* The system's own Japanese face, whatever language the Mac is in. */
        font = CTFontCreateUIFontForLanguage(kCTFontUIFontSystem, 16, CFSTR("ja"));
        font_size = 16;
    }
    return font != 0;
}
void yomibento_shell_font_free(void) { if (font) CFRelease(font); font = 0; }

int32_t yomibento_shell_glyph(uint32_t code, uint32_t size, int32_t n[5], uint8_t *alpha, size_t room) {
    @autoreleasepool {
        memset(n, 0, 5 * sizeof *n);
        if (!yomibento_shell_font()) return 0;
        if (font_size != size) {
            CTFontRef other = CTFontCreateCopyWithAttributes(font, size, 0, 0);
            CFRelease(font);
            font = other;
            font_size = size;
        }
        UniChar units[2];
        CFIndex count = CFStringGetSurrogatePairForLongCharacter(code, units) ? 2 : 1;
        if (count == 1) units[0] = (UniChar)code;
        CGGlyph glyphs[2] = {0, 0};
        CTFontRef use = (CTFontRef)CFRetain(font);
        if (!CTFontGetGlyphsForCharacters(use, units, glyphs, count)) {
            CFStringRef text = CFStringCreateWithCharacters(0, units, count);
            CFRelease(use);
            use = CTFontCreateForString(font, text, CFRangeMake(0, count));
            CFRelease(text);
            if (!CTFontGetGlyphsForCharacters(use, units, glyphs, count)) { CFRelease(use); return 0; }
        }
        CGSize step;
        CTFontGetAdvancesForGlyphs(use, kCTFontOrientationHorizontal, glyphs, &step, 1);
        CGRect r = CTFontGetBoundingRectsForGlyphs(use, kCTFontOrientationHorizontal, glyphs, 0, 1);
        n[4] = (int32_t)lround(step.width);
        if (r.size.width > 0 && r.size.height > 0) {
            int left = (int)floor(r.origin.x) - 1, low = (int)floor(r.origin.y) - 1;
            int w = (int)ceil(CGRectGetMaxX(r)) + 1 - left, h = (int)ceil(CGRectGetMaxY(r)) + 1 - low;
            if ((size_t)w * h <= room) {
                memset(alpha, 0, (size_t)w * h);
                CGContextRef c = CGBitmapContextCreate(alpha, w, h, 8, w, 0, (CGBitmapInfo)kCGImageAlphaOnly);
                if (c) {
                    CGContextSetGrayFillColor(c, 1, 1);
                    CGPoint at = CGPointMake(-left, -low);
                    CTFontDrawGlyphs(use, glyphs, &at, 1, c);
                    CGContextRelease(c);
                    n[0] = w;
                    n[1] = h;
                    n[2] = left;
                    n[3] = low + h;
                }
            }
        }
        CFRelease(use);
        return 1;
    }
}

/* Other processes */

static int launch(char *const *line, int in, int out, pid_t *pid) {
    posix_spawn_file_actions_t files;
    posix_spawnattr_t how;
    posix_spawn_file_actions_init(&files);
    posix_spawnattr_init(&how);
    posix_spawnattr_setflags(&how, POSIX_SPAWN_CLOEXEC_DEFAULT | POSIX_SPAWN_SETPGROUP);
    posix_spawn_file_actions_adddup2(&files, in, 0);
    if (out >= 0) posix_spawn_file_actions_adddup2(&files, out, 1);
    else posix_spawn_file_actions_addopen(&files, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&files, 2, "/dev/null", O_WRONLY, 0);
    if (getenv("YOMIBENTO_FOREGROUND")) posix_spawn_file_actions_adddup2(&files, 2, 2);
    int ok = !posix_spawn(pid, line[0], &files, &how, line, environ);
    posix_spawn_file_actions_destroy(&files);
    posix_spawnattr_destroy(&how);
    return ok;
}
static const char *myself(void) { return NSBundle.mainBundle.executablePath.fileSystemRepresentation; }
static void shut(int *fd) { if (*fd >= 0) close(*fd); *fd = -1; }

static pid_t worker;
static int to_worker = -1, from_worker = -1;
static dispatch_source_t worker_source;

int32_t yomibento_shell_worker_start(const char *command) {
    @autoreleasepool {
        int in[2] = {-1, -1}, out[2] = {-1, -1};
        yomibento_shell_worker_stop();
        if (pipe(in) || pipe(out)) { shut(&in[0]), shut(&in[1]); return 0; }
        char *mine[] = {(char *)myself(), "worker", 0}, *given[] = {"/bin/sh", "-c", (char *)command, 0};
        int ok = launch(command[0] ? given : mine, in[0], out[1], &worker);
        close(in[0]), close(out[1]);
        to_worker = in[1], from_worker = out[0];
        if (!ok) { worker = 0; shut(&to_worker), shut(&from_worker); return 0; }
        fcntl(to_worker, F_SETFD, FD_CLOEXEC), fcntl(from_worker, F_SETFD, FD_CLOEXEC);
        fcntl(from_worker, F_SETFL, O_NONBLOCK);
        worker_source = dispatch_source_create(DISPATCH_SOURCE_TYPE_READ, from_worker, 0, dispatch_get_main_queue());
        dispatch_source_set_event_handler(worker_source, ^{ if (![queue containsObject:@"worker"]) tell(@"worker"); });
        dispatch_resume(worker_source);
        return 1;
    }
}
int32_t yomibento_shell_worker_write(const uint8_t *data, size_t size) { return to_worker >= 0 && write(to_worker, data, size) == (ssize_t)size; }
int64_t yomibento_shell_worker_read(uint8_t *out, size_t size) {
    if (from_worker < 0) return -1;
    ssize_t n = read(from_worker, out, size);
    if (n > 0) return n;
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) return 0;
    yomibento_shell_worker_stop();
    return -1;
}
void yomibento_shell_worker_stop(void) {
    int status;
    if (worker_source) { dispatch_source_cancel(worker_source); worker_source = nil; }
    shut(&to_worker), shut(&from_worker);
    if (worker > 0 && !waitpid(worker, &status, WNOHANG)) { kill(worker, SIGKILL); waitpid(worker, &status, 0); }
    worker = 0;
}

/* Holding a game still */

static pid_t held, guard;
static int leash = -1;
static time_t held_until;

int32_t yomibento_shell_freeze(uint32_t pid) {
    @autoreleasepool {
        int in[2];
        char number[16];
        if (held) return 1;
        if (pid <= 1 || pipe(in)) return 0;
        snprintf(number, sizeof number, "%u", pid);
        char *line[] = {(char *)myself(), "guard", number, 0};
        int ok = launch(line, in[0], -1, &guard);
        close(in[0]);
        leash = in[1];
        fcntl(leash, F_SETFD, FD_CLOEXEC);
        /* From here on the guard wakes the game whatever happens to us. */
        if (!ok || kill((pid_t)pid, SIGSTOP)) {
            if (ok) { kill(guard, SIGKILL); waitpid(guard, 0, 0); }
            shut(&leash);
            return 0;
        }
        held = (pid_t)pid;
        held_until = time(0) + LIMIT_SECONDS;
        return 1;
    }
}
int32_t yomibento_shell_frozen(void) {
    int status;
    if (held && (time(0) >= held_until || waitpid(guard, &status, WNOHANG))) yomibento_shell_thaw();
    return held != 0;
}
void yomibento_shell_thaw(void) {
    int status;
    if (!held) return;
    kill(held, SIGCONT);
    held = 0;
    if (write(leash, "x", 1) < 0) {}
    shut(&leash);
    waitpid(guard, &status, 0);
}
int32_t yomibento_shell_guard(uint32_t pid) {
    char c;
    struct pollfd in = {0, POLLIN, 0};
    signal(SIGTERM, SIG_IGN), signal(SIGHUP, SIG_IGN), signal(SIGINT, SIG_IGN);
    /* A letter: all is well. The end of the pipe, or no word at all: wake the game. */
    if (pid > 1 && !(poll(&in, 1, (LIMIT_SECONDS + 5) * 1000) > 0 && read(0, &c, 1) == 1)) kill((pid_t)pid, SIGCONT);
    return 0;
}

/* Files and other programs */

int32_t yomibento_shell_append(const char *path, const uint8_t *data, size_t size) {
    int f = open(path, O_CREAT | O_APPEND | O_WRONLY | O_CLOEXEC, 0600);
    if (f < 0) return 0;
    off_t start = lseek(f, 0, SEEK_END);
    ssize_t n = write(f, data, size);
    if (n > 0 && (size_t)n != size && lseek(f, 0, SEEK_END) == start + n) ftruncate(f, start);
    close(f);
    return n == (ssize_t)size;
}
int32_t yomibento_shell_open_study(void) {
    @autoreleasepool {
        NSURL *app = [NSURL fileURLWithPath:[NSHomeDirectory() stringByAppendingPathComponent:@"Applications/Ukiwa Study.app"]];
        return [app checkResourceIsReachableAndReturnError:nil] && [NSWorkspace.sharedWorkspace openURL:app];
    }
}
int32_t yomibento_shell_say(const char *data, const char *text) {
    @autoreleasepool {
        (void)data;
        NSString *study = [NSHomeDirectory() stringByAppendingPathComponent:@"Applications/Ukiwa Study.app/Contents/MacOS/yomibento-study"];
        NSTask *task = [NSTask new];
        task.executableURL = [NSURL fileURLWithPath:study];
        task.arguments = @[@"say", @(text)];
        return [task launchAndReturnError:nil];
    }
}
int32_t yomibento_shell_copy(const char *text) {
    @autoreleasepool {
        NSString *given = @(text);
        NSPasteboard *board = NSPasteboard.generalPasteboard;
        if (!given) return 0;
        [board clearContents];
        return [board setString:given forType:NSPasteboardTypeString];
    }
}
int32_t yomibento_shell_startup(int32_t on) {
    @autoreleasepool {
        NSString *agents = [NSHomeDirectory() stringByAppendingPathComponent:@"Library/LaunchAgents"];
        NSString *file = [agents stringByAppendingPathComponent:@"io.github.betoweber.yomibento.plist"];
        NSFileManager *files = NSFileManager.defaultManager;
        if (on < 0) return [files fileExistsAtPath:file];
        if (!on) return ![files fileExistsAtPath:file] || [files removeItemAtPath:file error:nil];
        [files createDirectoryAtPath:agents withIntermediateDirectories:YES attributes:nil error:nil];
        /* Through `open`, so that it is the app that macOS allowed to record the screen. */
        NSDictionary *agent = @{@"Label": @"io.github.betoweber.yomibento", @"RunAtLoad": @YES,
                                @"ProgramArguments": @[@"/usr/bin/open", @"-g", NSBundle.mainBundle.bundlePath, @"--args", @"background"]};
        return [agent writeToURL:[NSURL fileURLWithPath:file] error:nil];
    }
}
void yomibento_shell_alert(const char *text) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSAlert *a = [NSAlert new];
        a.messageText = @"Ukiwa";
        a.informativeText = @(text);
        [a runModal];
    }
}
