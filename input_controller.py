"""
ScrollPad OS-aware Input Controller.
Handles smooth high-resolution scrolling, mouse tracking, clicks, and keys
across Windows (ctypes SendInput), macOS (Quartz / pynput), and Linux (pynput).
"""

import ctypes
from ctypes import wintypes
import logging
import platform
import time

logger = logging.getLogger("scrollpad.input")

CURRENT_OS = platform.system()

# Try importing pynput for fallbacks / cross-platform
try:
    from pynput.mouse import Controller as PynputMouse, Button as PynputButton
    from pynput.keyboard import Controller as PynputKeyboard, Key as PynputKey
    PYNPUT_AVAILABLE = True
except ImportError:
    PYNPUT_AVAILABLE = False
    logger.warning("pynput not found; fallback will rely purely on OS-native APIs")

# Check macOS Quartz
QUARTZ_AVAILABLE = False
if CURRENT_OS == "Darwin":
    try:
        import Quartz
        QUARTZ_AVAILABLE = True
    except ImportError:
        QUARTZ_AVAILABLE = False

# Win32 SendInput & Touch Injection Structures & Constants
if CURRENT_OS == "Windows":
    # Enable Per-Monitor V2 DPI Awareness safely
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    # Ensure desktop access
    try:
        hDesk = ctypes.windll.user32.OpenDesktopW("default", 0, False, 0x01FF)
        if hDesk:
            ctypes.windll.user32.SetThreadDesktop(hDesk)
    except Exception:
        pass

    ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("u", _INPUT_UNION),
        ]

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    class POINTER_INFO(ctypes.Structure):
        _fields_ = [
            ("pointerType", wintypes.DWORD),
            ("pointerId", wintypes.UINT),
            ("frameId", wintypes.UINT),
            ("pointerFlags", wintypes.DWORD),
            ("sourceDevice", wintypes.HANDLE),
            ("hwndTarget", wintypes.HWND),
            ("ptPixelLocation", POINT),
            ("ptHimetricLocation", POINT),
            ("ptPixelLocationRaw", POINT),
            ("ptHimetricLocationRaw", POINT),
            ("dwTime", wintypes.DWORD),
            ("historyCount", wintypes.UINT),
            ("InputData", wintypes.INT),
            ("KeyStates", wintypes.DWORD),
            ("PerformanceCount", ctypes.c_uint64),
            ("ButtonChangeType", wintypes.DWORD),
        ]

    class POINTER_TOUCH_INFO(ctypes.Structure):
        _fields_ = [
            ("pointerInfo", POINTER_INFO),
            ("touchFlags", wintypes.DWORD),
            ("touchMask", wintypes.DWORD),
            ("rcContact", RECT),
            ("rcContactRaw", RECT),
            ("orientation", wintypes.UINT),
            ("pressure", wintypes.UINT),
        ]

    INPUT_MOUSE = 0
    INPUT_KEYBOARD = 1

    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010
    MOUSEEVENTF_WHEEL = 0x0800
    MOUSEEVENTF_HWHEEL = 0x1000

    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002

    PT_TOUCH = 2
    POINTER_FLAG_INRANGE = 0x00000002
    POINTER_FLAG_INCONTACT = 0x00000004
    POINTER_FLAG_DOWN = 0x00010000
    POINTER_FLAG_UPDATE = 0x00020000
    POINTER_FLAG_UP = 0x00040000

    TOUCH_MASK_CONTACTAREA = 0x00000001
    TOUCH_MASK_ORIENTATION = 0x00000002
    TOUCH_MASK_PRESSURE = 0x00000004
    TOUCH_FEEDBACK_NONE = 0x3

    EXTENDED_KEYS = {
        "left",
        "right",
        "up",
        "down",
        "pageup",
        "pagedown",
        "home",
        "end",
        "insert",
        "delete",
    }

    VK_MAP = {
        "left": 0x25,
        "up": 0x26,
        "right": 0x27,
        "down": 0x28,
        "space": 0x20,
        "pageup": 0x21,
        "pagedown": 0x22,
        "home": 0x24,
        "end": 0x23,
        "enter": 0x0D,
    }


class InputController:
    def __init__(self):
        self.os_name = CURRENT_OS
        self._accum_scroll_y = 0.0
        self._accum_scroll_x = 0.0
        self._accum_move_x = 0.0
        self._accum_move_y = 0.0

        self._touch_injection_ready = False
        self._pinch_active = False
        self._pinch_base_half = 60
        self._pinch_anchor_x = 0
        self._pinch_anchor_y = 0
        self._pinch_screen_w = 1920
        self._pinch_screen_h = 1080

        if self.os_name == "Windows":
            try:
                ctypes.windll.user32.InitializeTouchInjection.argtypes = [wintypes.UINT, wintypes.DWORD]
                ctypes.windll.user32.InitializeTouchInjection.restype = wintypes.BOOL
                res = ctypes.windll.user32.InitializeTouchInjection(2, TOUCH_FEEDBACK_NONE)
                self._touch_injection_ready = bool(res)
                if self._touch_injection_ready:
                    ctypes.windll.user32.InjectTouchInput.argtypes = [wintypes.UINT, ctypes.POINTER(POINTER_TOUCH_INFO)]
                    ctypes.windll.user32.InjectTouchInput.restype = wintypes.BOOL
                    logger.info("Windows Touch Injection initialized successfully")
                else:
                    logger.warning(f"InitializeTouchInjection returned 0 (err={ctypes.GetLastError()})")
            except Exception as e:
                logger.warning(f"Failed to initialize touch injection: {e}")
                self._touch_injection_ready = False

        self._pynput_mouse = PynputMouse() if PYNPUT_AVAILABLE else None
        self._pynput_keyboard = PynputKeyboard() if PYNPUT_AVAILABLE else None

        logger.info(f"Initialized InputController on {self.os_name} (Quartz={QUARTZ_AVAILABLE}, Pynput={PYNPUT_AVAILABLE})")

    def scroll(self, dx: float = 0.0, dy: float = 0.0):
        """
        Smooth scrolling (horizontal and vertical).
        dy > 0: scroll up (forward wheel)
        dy < 0: scroll down (backward wheel)
        dx > 0: scroll right (tilt right)
        dx < 0: scroll left (tilt left)
        """
        # Reset accumulator when reversing direction to eliminate deadzone drag
        if dx != 0.0:
            if dx * self._accum_scroll_x < 0:
                self._accum_scroll_x = 0.0
        if dy != 0.0:
            if dy * self._accum_scroll_y < 0:
                self._accum_scroll_y = 0.0

        if self.os_name == "Windows":
            self._scroll_windows(dx, dy)
        elif self.os_name == "Darwin" and QUARTZ_AVAILABLE:
            self._scroll_macos_quartz(dx, dy)
        elif self._pynput_mouse:
            self._scroll_pynput(dx, dy)
        else:
            logger.warning("No backend available for scrolling")

    def move(self, dx: float, dy: float):
        """Relative cursor movement for trackpad mode."""
        if self.os_name == "Windows":
            self._move_windows(dx, dy)
        elif self._pynput_mouse:
            self._move_pynput(dx, dy)

    def click(self, button: str = "left", double: bool = False):
        """Mouse click (left, right)."""
        if self.os_name == "Windows":
            self._click_windows(button, double)
        elif self._pynput_mouse:
            self._click_pynput(button, double)

    def mouse_down(self, button: str = "left"):
        """Presses mouse button down without releasing."""
        if self.os_name == "Windows":
            self._mouse_down_windows(button)
        elif self._pynput_mouse:
            btn = PynputButton.right if button.lower() == "right" else PynputButton.left
            self._pynput_mouse.press(btn)

    def mouse_up(self, button: str = "left"):
        """Releases pressed mouse button."""
        if self.os_name == "Windows":
            self._mouse_up_windows(button)
        elif self._pynput_mouse:
            btn = PynputButton.right if button.lower() == "right" else PynputButton.left
            self._pynput_mouse.release(btn)

    def key_down(self, key_name: str) -> bool:
        """Presses a key down (without releasing)."""
        if self.os_name == "Windows":
            return self._key_down_windows(key_name)
        elif self._pynput_keyboard:
            k = self._resolve_pynput_key(key_name)
            if k:
                self._pynput_keyboard.press(k)
                return True
        return False

    def key_up(self, key_name: str) -> bool:
        """Releases a pressed key."""
        if self.os_name == "Windows":
            return self._key_up_windows(key_name)
        elif self._pynput_keyboard:
            k = self._resolve_pynput_key(key_name)
            if k:
                self._pynput_keyboard.release(k)
                return True
        return False

    def key(self, key_name: str, dwell: float = 0.035):
        """Keyboard keystroke with safe dwell."""
        self.key_down(key_name)
        if dwell > 0:
            time.sleep(dwell)
        self.key_up(key_name)

    def pinch_start(self):
        """Initiates smooth optical pinch-to-zoom."""
        if self.os_name == "Windows" and self._touch_injection_ready:
            self._pinch_start_windows()

    def pinch_update(self, scale: float):
        """Updates smooth optical pinch-to-zoom scaling factor."""
        if self.os_name == "Windows" and self._touch_injection_ready:
            self._pinch_update_windows(scale)

    def pinch_end(self):
        """Ends smooth optical pinch-to-zoom and restores cursor visibility."""
        self._accum_scroll_x = 0.0
        self._accum_scroll_y = 0.0
        if self.os_name == "Windows" and self._touch_injection_ready:
            self._pinch_end_windows()

    # --- Windows Implementation ---
    def _scroll_windows(self, dx: float, dy: float):
        if dy != 0.0:
            if dy * self._accum_scroll_y < 0:
                self._accum_scroll_y = 0.0
            self._accum_scroll_y += dy
            step_y = int(self._accum_scroll_y)
            if step_y != 0:
                self._accum_scroll_y -= step_y
        else:
            step_y = 0

        if dx != 0.0:
            if dx * self._accum_scroll_x < 0:
                self._accum_scroll_x = 0.0
            self._accum_scroll_x += dx
            step_x = int(self._accum_scroll_x)
            if step_x != 0:
                self._accum_scroll_x -= step_x
        else:
            step_x = 0

        if step_y == 0 and step_x == 0:
            return

        inputs = []
        if step_y != 0:
            val_y = step_y & 0xFFFFFFFF
            inp_y = INPUT(
                type=INPUT_MOUSE,
                u=_INPUT_UNION(
                    mi=MOUSEINPUT(
                        dx=0,
                        dy=0,
                        mouseData=val_y,
                        dwFlags=MOUSEEVENTF_WHEEL,
                        time=0,
                        dwExtraInfo=0,
                    )
                ),
            )
            inputs.append(inp_y)

        if step_x != 0:
            val_x = step_x & 0xFFFFFFFF
            inp_x = INPUT(
                type=INPUT_MOUSE,
                u=_INPUT_UNION(
                    mi=MOUSEINPUT(
                        dx=0,
                        dy=0,
                        mouseData=val_x,
                        dwFlags=MOUSEEVENTF_HWHEEL,
                        time=0,
                        dwExtraInfo=0,
                    )
                ),
            )
            inputs.append(inp_x)

        if inputs:
            arr = (INPUT * len(inputs))(*inputs)
            ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def _move_windows(self, dx: float, dy: float):
        self._accum_move_x += dx
        self._accum_move_y += dy

        step_x = int(self._accum_move_x)
        step_y = int(self._accum_move_y)

        if step_x != 0:
            self._accum_move_x -= step_x
        if step_y != 0:
            self._accum_move_y -= step_y

        if step_x == 0 and step_y == 0:
            return

        inp = INPUT(
            type=INPUT_MOUSE,
            u=_INPUT_UNION(
                mi=MOUSEINPUT(
                    dx=step_x,
                    dy=step_y,
                    mouseData=0,
                    dwFlags=MOUSEEVENTF_MOVE,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        arr = (INPUT * 1)(inp)
        ctypes.windll.user32.SendInput(1, arr, ctypes.sizeof(INPUT))

    def _click_windows(self, button: str, double: bool = False):
        if button.lower() == "right":
            down_f = MOUSEEVENTF_RIGHTDOWN
            up_f = MOUSEEVENTF_RIGHTUP
        else:
            down_f = MOUSEEVENTF_LEFTDOWN
            up_f = MOUSEEVENTF_LEFTUP

        def make_click():
            inp_d = INPUT(
                type=INPUT_MOUSE,
                u=_INPUT_UNION(mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=down_f, time=0, dwExtraInfo=0)),
            )
            inp_u = INPUT(
                type=INPUT_MOUSE,
                u=_INPUT_UNION(mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=up_f, time=0, dwExtraInfo=0)),
            )
            arr = (INPUT * 2)(inp_d, inp_u)
            ctypes.windll.user32.SendInput(2, arr, ctypes.sizeof(INPUT))

        make_click()
        if double:
            time.sleep(0.05)
            make_click()

    def _mouse_down_windows(self, button: str = "left"):
        flag = MOUSEEVENTF_RIGHTDOWN if button.lower() == "right" else MOUSEEVENTF_LEFTDOWN
        inp = INPUT(
            type=INPUT_MOUSE,
            u=_INPUT_UNION(mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=flag, time=0, dwExtraInfo=0)),
        )
        arr = (INPUT * 1)(inp)
        ctypes.windll.user32.SendInput(1, arr, ctypes.sizeof(INPUT))

    def _mouse_up_windows(self, button: str = "left"):
        flag = MOUSEEVENTF_RIGHTUP if button.lower() == "right" else MOUSEEVENTF_LEFTUP
        inp = INPUT(
            type=INPUT_MOUSE,
            u=_INPUT_UNION(mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=flag, time=0, dwExtraInfo=0)),
        )
        arr = (INPUT * 1)(inp)
        ctypes.windll.user32.SendInput(1, arr, ctypes.sizeof(INPUT))

    def _key_down_windows(self, key_name: str) -> bool:
        k_lower = key_name.lower()
        vk = VK_MAP.get(k_lower)
        if not vk:
            return False
        scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
        flags = 0
        if k_lower in EXTENDED_KEYS:
            flags |= KEYEVENTF_EXTENDEDKEY

        inp = INPUT(
            type=INPUT_KEYBOARD,
            u=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)),
        )
        arr = (INPUT * 1)(inp)
        ctypes.windll.user32.SendInput(1, arr, ctypes.sizeof(INPUT))
        return True

    def _key_up_windows(self, key_name: str) -> bool:
        k_lower = key_name.lower()
        vk = VK_MAP.get(k_lower)
        if not vk:
            return False
        scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
        flags = KEYEVENTF_KEYUP
        if k_lower in EXTENDED_KEYS:
            flags |= KEYEVENTF_EXTENDEDKEY

        inp = INPUT(
            type=INPUT_KEYBOARD,
            u=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)),
        )
        arr = (INPUT * 1)(inp)
        ctypes.windll.user32.SendInput(1, arr, ctypes.sizeof(INPUT))
        return True

    def _create_touch_contact(self, pid: int, x: int, y: int, flags: int):
        t = POINTER_TOUCH_INFO()
        t.pointerInfo.pointerType = PT_TOUCH
        t.pointerInfo.pointerId = pid
        t.pointerInfo.ptPixelLocation.x = int(x)
        t.pointerInfo.ptPixelLocation.y = int(y)
        t.pointerInfo.pointerFlags = flags
        t.touchFlags = 0
        t.touchMask = TOUCH_MASK_CONTACTAREA | TOUCH_MASK_ORIENTATION | TOUCH_MASK_PRESSURE
        t.rcContact.left = int(x - 2)
        t.rcContact.right = int(x + 2)
        t.rcContact.top = int(y - 2)
        t.rcContact.bottom = int(y + 2)
        t.orientation = 90
        t.pressure = 512
        return t

    def _pinch_start_windows(self):
        try:
            pt = POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            sw = ctypes.windll.user32.GetSystemMetrics(0)  # SM_CXSCREEN
            sh = ctypes.windll.user32.GetSystemMetrics(1)  # SM_CYSCREEN
            self._pinch_screen_w = max(sw, 800)
            self._pinch_screen_h = max(sh, 600)

            base_half = min(260, self._pinch_screen_w // 5)
            self._pinch_base_half = base_half

            # Clamp anchor_x safely within [base_half + 20, screen_w - base_half - 20]
            min_x = base_half + 20
            max_x = max(min_x, self._pinch_screen_w - base_half - 20)
            if max_x > min_x:
                anchor_x = max(min_x, min(pt.x, max_x))
            else:
                anchor_x = self._pinch_screen_w // 2

            # Clamp anchor_y within [60, screen_h - 60]
            anchor_y = max(60, min(pt.y, self._pinch_screen_h - 60))

            self._pinch_anchor_x = anchor_x
            self._pinch_anchor_y = anchor_y

            flags = POINTER_FLAG_DOWN | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT
            arr = (POINTER_TOUCH_INFO * 2)(
                self._create_touch_contact(0, anchor_x - base_half, anchor_y, flags),
                self._create_touch_contact(1, anchor_x + base_half, anchor_y, flags),
            )
            res = ctypes.windll.user32.InjectTouchInput(2, arr)
            self._pinch_active = bool(res)
        except Exception as e:
            logger.warning(f"Error during pinch_start_windows: {e}")
            self._pinch_active = False

    def _pinch_update_windows(self, scale: float):
        if not self._pinch_active:
            return
        try:
            if scale >= 1.0:
                effective_scale = 1.0 + (scale - 1.0) * 1.5
            else:
                effective_scale = max(0.06, 1.0 - (1.0 - scale) * 1.85)

            max_half = max(40, min(self._pinch_anchor_x - 10, self._pinch_screen_w - 10 - self._pinch_anchor_x))
            half_dist = int(max(18, min(self._pinch_base_half * effective_scale, max_half)))

            flags = POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT
            arr = (POINTER_TOUCH_INFO * 2)(
                self._create_touch_contact(0, self._pinch_anchor_x - half_dist, self._pinch_anchor_y, flags),
                self._create_touch_contact(1, self._pinch_anchor_x + half_dist, self._pinch_anchor_y, flags),
            )
            ctypes.windll.user32.InjectTouchInput(2, arr)
        except Exception as e:
            logger.warning(f"Error during pinch_update_windows: {e}")

    def _pinch_end_windows(self):
        self._accum_scroll_x = 0.0
        self._accum_scroll_y = 0.0
        if not self._pinch_active:
            return
        self._pinch_active = False
        try:
            flags = POINTER_FLAG_UP
            base_half = getattr(self, "_pinch_base_half", 60)
            arr = (POINTER_TOUCH_INFO * 2)(
                self._create_touch_contact(0, self._pinch_anchor_x - base_half, self._pinch_anchor_y, flags),
                self._create_touch_contact(1, self._pinch_anchor_x + base_half, self._pinch_anchor_y, flags),
            )
            ctypes.windll.user32.InjectTouchInput(2, arr)
        except Exception as e:
            logger.warning(f"Error during pinch_end_windows touch up: {e}")

        # Send tiny relative mouse nudge (+1, -1) via SendInput(MOUSEEVENTF_MOVE) to restore visible cursor
        try:
            nudge1 = INPUT(
                type=INPUT_MOUSE,
                u=_INPUT_UNION(mi=MOUSEINPUT(dx=1, dy=1, mouseData=0, dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=0)),
            )
            nudge2 = INPUT(
                type=INPUT_MOUSE,
                u=_INPUT_UNION(mi=MOUSEINPUT(dx=-1, dy=-1, mouseData=0, dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=0)),
            )
            arr_nudge = (INPUT * 2)(nudge1, nudge2)
            ctypes.windll.user32.SendInput(2, arr_nudge, ctypes.sizeof(INPUT))
        except Exception as e:
            logger.warning(f"Error during cursor restore nudge: {e}")

    # --- macOS Quartz Implementation ---
    def _scroll_macos_quartz(self, dx: float, dy: float):
        # Quartz kCGScrollEventUnitPixel = 0
        try:
            # Note: dy in Quartz is positive for scrolling down, negative for scrolling up or vice versa depending on natural scroll
            event = Quartz.CGEventCreateScrollWheelEvent(
                None,
                0,  # kCGScrollEventUnitPixel
                2,  # wheelCount
                int(dy),
                int(dx),
            )
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        except Exception as e:
            logger.error(f"Quartz scroll error: {e}")
            if self._pynput_mouse:
                self._scroll_pynput(dx, dy)

    # --- Cross-platform pynput fallbacks ---
    def _scroll_pynput(self, dx: float, dy: float):
        # pynput scroll takes units of notch (roughly dy / 120.0 or dy / 10.0 depending on platform)
        # On Linux/macOS pynput: dy > 0 is up, dy < 0 is down
        unit_y = dy / 40.0
        unit_x = dx / 40.0
        self._pynput_mouse.scroll(unit_x, unit_y)

    def _move_pynput(self, dx: float, dy: float):
        self._pynput_mouse.move(int(dx), int(dy))

    def _click_pynput(self, button: str, double: bool = False):
        btn = PynputButton.right if button.lower() == "right" else PynputButton.left
        click_count = 2 if double else 1
        self._pynput_mouse.click(btn, click_count)

    def _resolve_pynput_key(self, key_name: str):
        if not PYNPUT_AVAILABLE or not self._pynput_keyboard:
            return None
        key_map = {
            "left": PynputKey.left,
            "right": PynputKey.right,
            "up": PynputKey.up,
            "down": PynputKey.down,
            "space": PynputKey.space,
            "pageup": PynputKey.page_up,
            "pagedown": PynputKey.page_down,
            "enter": PynputKey.enter,
        }
        k = key_map.get(key_name.lower())
        if k:
            return k
        elif len(key_name) == 1:
            return key_name
        return None

    def _key_pynput(self, key_name: str):
        k = self._resolve_pynput_key(key_name)
        if k and self._pynput_keyboard:
            self._pynput_keyboard.tap(k)
