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

# Win32 SendInput Structures & Constants
if CURRENT_OS == "Windows":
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

    VK_CONTROL = 0x11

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
        self._accum_wheel_y = 0.0
        self._accum_wheel_x = 0.0
        self._accum_move_x = 0.0
        self._accum_move_y = 0.0

        self._pynput_mouse = PynputMouse() if PYNPUT_AVAILABLE else None
        self._pynput_keyboard = PynputKeyboard() if PYNPUT_AVAILABLE else None

        logger.info(f"Initialized InputController on {self.os_name} (Quartz={QUARTZ_AVAILABLE}, Pynput={PYNPUT_AVAILABLE})")

    def scroll(self, dx: float, dy: float):
        """
        Smooth scrolling.
        dy > 0: scroll up (forward wheel)
        dy < 0: scroll down (backward wheel)
        """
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

    def zoom(self, direction: int):
        """
        Pinch-to-zoom simulation using Ctrl + MouseWheel.
        direction: +1 for zoom in, -1 for zoom out
        """
        if self.os_name == "Windows":
            self._zoom_windows(direction)
        elif self._pynput_mouse and self._pynput_keyboard:
            self._zoom_pynput(direction)
        else:
            logger.warning("No backend available for zoom")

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

    # --- Windows Implementation ---
    def _scroll_windows(self, dx: float, dy: float):
        self._accum_wheel_y += dy
        self._accum_wheel_x += dx

        step_y = int(self._accum_wheel_y)
        step_x = int(self._accum_wheel_x)

        if step_y != 0:
            self._accum_wheel_y -= step_y
        if step_x != 0:
            self._accum_wheel_x -= step_x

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

    def _zoom_windows(self, direction: int):
        wheel_delta = 120 if direction > 0 else -120
        scan_ctrl = ctypes.windll.user32.MapVirtualKeyW(VK_CONTROL, 0)

        inp_ctrl_down = INPUT(
            type=INPUT_KEYBOARD,
            u=_INPUT_UNION(ki=KEYBDINPUT(wVk=VK_CONTROL, wScan=scan_ctrl, dwFlags=0, time=0, dwExtraInfo=0)),
        )
        val_wheel = wheel_delta & 0xFFFFFFFF
        inp_wheel = INPUT(
            type=INPUT_MOUSE,
            u=_INPUT_UNION(
                mi=MOUSEINPUT(
                    dx=0,
                    dy=0,
                    mouseData=val_wheel,
                    dwFlags=MOUSEEVENTF_WHEEL,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        inp_ctrl_up = INPUT(
            type=INPUT_KEYBOARD,
            u=_INPUT_UNION(ki=KEYBDINPUT(wVk=VK_CONTROL, wScan=scan_ctrl, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)),
        )

        try:
            arr_press = (INPUT * 2)(inp_ctrl_down, inp_wheel)
            ctypes.windll.user32.SendInput(2, arr_press, ctypes.sizeof(INPUT))
        finally:
            arr_release = (INPUT * 1)(inp_ctrl_up)
            ctypes.windll.user32.SendInput(1, arr_release, ctypes.sizeof(INPUT))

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

    def _zoom_pynput(self, direction: int):
        if not PYNPUT_AVAILABLE or not self._pynput_mouse or not self._pynput_keyboard:
            return
        wheel_steps = 1 if direction > 0 else -1
        try:
            self._pynput_keyboard.press(PynputKey.ctrl)
            self._pynput_mouse.scroll(0, wheel_steps)
        finally:
            self._pynput_keyboard.release(PynputKey.ctrl)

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
