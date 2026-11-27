# ScrollPad — Wireless Remote Scroll & Trackpad

ScrollPad is a lightweight, zero-bloat local remote-control server that turns your smartphone's mobile browser into a low-latency wireless scrollpad, trackpad, and chapter controller for your PC or Mac. Built specifically for comfortable reading of manhwa, webtoons, comics, and web novels from a distance—without installing any app on your phone.

Scan a QR code in your terminal, and your phone connects directly to your host machine over your local Wi-Fi via WebSockets to drive native OS-level high-resolution scrolling, mouse movement, drag-and-drop, keyboard navigation, and native optical pinch-to-zoom.

---

## Table of Contents

- [Features & Functionalities](#features--functionalities)
- [Project Structure](#project-structure)
- [How to Run](#how-to-run)
  - [Prerequisites](#prerequisites)
  - [Quick Launch (Recommended)](#quick-launch-recommended)
  - [Manual Setup](#manual-setup)
  - [CLI Options & Port Handling](#cli-options--port-handling)
  - [Verification Test](#verification-test)
- [Controls & Gesture Guide](#controls--gesture-guide)
- [Technical Architecture](#technical-architecture)
  - [1. Server, LAN Discovery & WebSocket Protocol (`server.py`)](#1-server-lan-discovery--websocket-protocol-serverpy)
  - [2. Touch Physics, Vector Momentum & Gesture Arbitration (`static/index.html`)](#2-touch-physics-vector-momentum--gesture-arbitration-staticindexhtml)
  - [3. OS-Native Input Execution (`input_controller.py`)](#3-os-native-input-execution-input_controllerpy)
- [Dependencies](#dependencies)

---

## Features & Functionalities

- **Zero-App Pairing via Terminal QR Code**: Automatically detects your host machine's active LAN IPv4 address and prints an inverted ASCII QR code directly in the terminal.
- **OLED-Dark Single-Page Mobile UI**: Pure `#000000` background with translucent glass controls, safe-area inset support, pull-to-refresh blocking (`touch-action: none`, `overscroll-behavior: none`), and Screen Wake Lock support.
- **Dual Operating Modes**:
  - **Scroll Mode (Default)**: Tuned for effortless one-handed vertical reading with momentum inertia, blind horizontal chapter swipes, and double-tap mode switching.
  - **Trackpad Mode**: Full cursor control with jitter filtering, speed acceleration, tap-to-click, double-tap-and-hold drag, 2-finger right-click, and hold-to-exit.
- **Unified 2-Finger Gestures (Both Modes)**:
  - **2-Finger 2D Scroll / Pan**: Smooth vertical and horizontal scrolling with rail-locking, cross-axis breakaway, and 2D vector momentum.
  - **Native Optical Pinch-to-Zoom**: Smooth 2-contact pinch-to-zoom on Windows via the Win32 Touch Injection API.
- **Continuous Auto-Scroll**: Hands-free reading mode with adjustable speed (`1x`–`5x`) that pauses immediately whenever you touch the pad.
- **Collapsible Bottom Control Strip**: Draggable drawer handle with velocity-aware snapping, containing Previous/Next chapter keys (`Left`/`Right` arrows), Auto-Scroll controls, and the Scroll/Trackpad mode toggle.
- **Persistent Client Settings**: Scroll sensitivity (`0.5x`–`4.0x`), trackpad sensitivity (`0.3x`–`2.5x`), natural scrolling direction, haptic feedback (`navigator.vibrate`), and auto-scroll speed are saved in `localStorage`.
- **Automatic Reconnection & Safety Cleanup**: Exponential-backoff WebSocket reconnection, 10-second heartbeat pings, and automatic server-side release of held mouse buttons or touch contacts if a client disconnects unexpectedly.

---

## Project Structure

```text
.
├── server.py              # FastAPI + Uvicorn HTTP/WebSocket server, LAN IP & QR banner
├── input_controller.py    # OS-aware input engine (Win32 ctypes, macOS Quartz, pynput)
├── static/
│   └── index.html         # Single-page mobile touch client (UI, physics, WebSocket client)
├── start.bat              # Windows one-click venv setup & server launcher
├── start.sh               # macOS / Linux venv setup & server launcher
├── test_server.py         # Automated HTTP + WebSocket verification test script
└── requirements.txt       # Python dependencies
```

---

## How to Run

### Prerequisites

- **Python 3** installed on the host computer.
- Your **host computer** and **smartphone** must be connected to the **same local Wi-Fi / LAN network**.
- **OS Permissions**:
  - **Windows**: Allow Python / Uvicorn through Windows Defender Firewall on Private networks if prompted.
  - **macOS**: Grant **Accessibility** permissions to your terminal app (or Python binary) in *System Settings → Privacy & Security → Accessibility* so simulated mouse/keyboard events are permitted.

### Quick Launch (Recommended)

- **Windows**:
  Double-click `start.bat` or run it from a terminal:
  ```cmd
  start.bat
  ```
- **macOS / Linux**:
  Make the script executable once and run it:
  ```bash
  chmod +x start.sh
  ./start.sh
  ```

Both launcher scripts automatically create a `.venv` virtual environment (if missing), upgrade `pip`, install packages from `requirements.txt`, and launch `server.py`.

### Manual Setup

```bash
# 1. Create and activate a virtual environment
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the server
python server.py
```

Once started, scan the **ASCII QR code** printed in your terminal with your phone's camera (or open `http://<LAN_IP>:<PORT>` manually in your mobile browser).

### CLI Options & Port Handling

`server.py` binds to `0.0.0.0:8000` by default. If port `8000` is already in use (for example, by a Docker container), `get_available_port()` automatically probes and selects the first open port from `[8008, 8080, 8888, 5000, 9000]`.

```bash
# Run on a custom port (or set the PORT environment variable)
python server.py --port 8080

# Force binding to the specified port without fallback
python server.py --port 8000 --force-port
```

### Verification Test

Run `test_server.py` to launch `server.py` in a subprocess (on port `8899` with `--force-port`) and verify `GET /`, `GET /api/info`, and real WebSocket frame delivery (`ping`, `scroll`, `move`, `click`, `key`):

```bash
python test_server.py
```

---

## Controls & Gesture Guide

| Mode | Gesture / Control | Action |
| :--- | :--- | :--- |
| **Scroll** | 1-Finger Vertical Swipe | Smooth vertical scroll with inertia physics on release |
| **Scroll** | 1-Finger Swipe Right | Next chapter (`Right` arrow key + `>` flash indicator) |
| **Scroll** | 1-Finger Swipe Left | Previous chapter (`Left` arrow key + `<` flash indicator) |
| **Scroll** | 1-Finger Double-Tap | Switch to **Trackpad** mode |
| **Trackpad** | 1-Finger Move | Move cursor (EMA-smoothed with velocity acceleration) |
| **Trackpad** | 1-Finger Tap | Left click |
| **Trackpad** | Double-Tap & Hold | Left mouse-down drag; releasing sends mouse-up |
| **Trackpad** | 2-Finger Tap | Right click |
| **Trackpad** | 1-Finger Hold (`750ms`) | Exit back to **Scroll** mode |
| **Both Modes** | 2-Finger Drag / Flick | 2D pan/scroll with rail-lock and 2D vector momentum |
| **Both Modes** | 2-Finger Pinch | Optical pinch-to-zoom (Windows Touch Injection) |
| **UI Strip** | Handle Drag / Tap | Collapse or expand the bottom control bar |
| **UI Strip** | `Auto` (`1x`–`5x`) | Continuous downward auto-scroll (any touch cancels it) |
| **Top Bar** | Gear / Expand Icons | Open Settings modal / Toggle browser fullscreen |

---

## Technical Architecture

ScrollPad is split into three tightly coordinated layers: a minimal async WebSocket bridge, a browser-side physics and gesture arbitration engine, and an OS-native input injector.

### 1. Server, LAN Discovery & WebSocket Protocol (`server.py`)

- **FastAPI + Uvicorn**: Serves `static/index.html` at `/`, exposes host metadata at `GET /api/info`, and handles bidirectional real-time input at `ws://<host>:<port>/ws`.
- **Zero-Packet LAN IP Detection**: `get_lan_ip()` opens a UDP `AF_INET` socket and calls `connect(("8.8.8.8", 80))`—which performs no network handshake—to inspect `getsockname()[0]` and discover the OS kernel's active outgoing LAN interface IPv4 address.
- **Compact JSON Wire Protocol**: Minimizes payload overhead per animation frame:
  - `{"t": "s", "dx": float, "dy": float}` — Vertical/horizontal scroll delta
  - `{"t": "m", "dx": float, "dy": float}` — Trackpad relative cursor delta
  - `{"t": "c", "b": "left"|"right", "d": bool}` — Mouse click / double-click
  - `{"t": "md", "b": "left"|"right"}` / `{"t": "mu", "b": "left"|"right"}` — Mouse button press & release
  - `{"t": "k", "k": str}` — Keystroke (`left`, `right`, `up`, `down`, `space`, `pageup`, `pagedown`, `home`, `end`, `enter`) with a `35ms` async key-down dwell
  - `{"t": "ps"}`, `{"t": "pu", "s": float}`, `{"t": "pe"}` — Pinch-to-zoom lifecycle (start, scale ratio, end)
  - `{"t": "p"}` → `{"t": "pong"}` — Heartbeat keepalive sent every 10 seconds
- **Frame Batching (`requestAnimationFrame`)**: On the client, high-frequency `touchmove` events accumulate into pending deltas and are flushed at most once per display refresh frame (`queueDelta`/`flushDeltas`, `flushPanDeltas`, and a pinch RAF gate), keeping network frames aligned with 60–120 Hz rendering without flooding the WebSocket.
- **Disconnect Safety**: If a WebSocket drops mid-drag or mid-pinch, the server's `finally` block guarantees `mouse_up("left")` and `pinch_end()` are executed so buttons or virtual touch contacts never stay stuck.

### 2. Touch Physics, Vector Momentum & Gesture Arbitration (`static/index.html`)

#### Direction-Vector 2-Finger Gesture Arbitration (`pending` → `pinch` | `pan`)
When two fingers touch the screen, the client records both touch identifiers (`id0`, `id1`), their starting positions, initial separation $d_0$, and midpoint $(\text{midX}_0, \text{midY}_0)$. During movement, it computes each finger's displacement vector from start, $\vec{v}_1$ and $\vec{v}_2$, and evaluates their **cosine similarity**:

$$\cos\theta = \frac{\vec{v}_1 \cdot \vec{v}_2}{\|\vec{v}_1\| \|\vec{v}_2\|}$$

- **2-Finger Pinch**: Locks to `pinch` when both fingers move at least `6px`, their vectors diverge ($\cos\theta < 0.2$), distance change $\Delta d \ge 16\text{px}$, and $\Delta d > 1.25 \times \text{midTravel}$.
- **1-Finger-Anchored Pinch**: If one finger stays stationary ($\min(\|\vec{v}_1\|, \|\vec{v}_2\|) < 6\text{px}$), requires stronger separation ($\Delta d \ge 30\text{px}$ and $\Delta d > 1.5 \times \text{midTravel}$).
- **Zero-Jump Baseline**: Records `pinchBaseDist = currentDist` at the exact frame the gesture locks to `pinch` (instead of $d_0$), ensuring scale begins smoothly at `1.000` without an initial zoom snap.
- **2D Pan**: Locks to `pan` when fingers move together ($\cos\theta > 0.35$ with $\text{midTravel} \ge 10\text{px}$) or when midpoint travel dominates separation change.

#### 1-Finger Scroll Inertia & Axis Arbitration
- **Axis Lock (`16px` threshold)**: Evaluates horizontal vs. vertical intent early. Horizontal chapter swipes block vertical scroll leakage (`dx: 0`), while left-thumb swipes use a relaxed ratio (`|dx| >= 0.9 * |dy|`) for one-handed ergonomics.
- **Exponential Friction Decay**: Maintains the last 5 velocity samples (`dy / dt`) and computes a linearly weighted average release velocity on lift (`weight = i + 1`). If the last sample occurred within `80ms`, `startInertia` drives a `requestAnimationFrame` loop (`dt` capped at `32ms`) decaying velocity by `0.94 ** (dt / 16.67)` per frame until `|v| <= 0.015`.

#### 2-Finger 2D Pan Smoothing, Rail-Locking & Vector Momentum
- **Cross-Axis Noise Floor & EMA**: Suppresses single-frame orthogonal jitter (`|dy| > 3.5 * |dx|` with `|dx| < 0.8`, and vice versa), applies a low-latency EMA (`alpha = 0.55`), and zeros subpixel capacitive noise below `0.35px`.
- **Rail-Locking with `22px` Breakaway Buffer**: Initial pan direction locks `panAxisMode` to `vertical`, `horizontal` (via a `1.6x` axis dominance check), or `free`. While rail-locked, off-axis deltas are suppressed until accumulated off-axis movement reaches `22px`, smoothly unlocking into `free` 2D scrolling.
- **2D Vector Momentum & Pause-to-Stop**:
  - Samples `(vx, vy)` over a rolling `75ms` window and clears an axis's velocity history only on deliberate direction reversals (`|step| >= 1.5px`).
  - **Pause-to-Stop**: If more than `65ms` elapses between the last non-zero pan movement and finger lift, momentum is suppressed so deliberate stops never coast.
  - Otherwise, if release speed $\sqrt{v_x^2 + v_y^2} \ge 0.65\text{ px/ms}$ (zeroing the suppressed axis if still rail-locked), `startTwoFingerInertia(vx, vy)` coasts in 2D using `0.92 ** (dt / 16.67)` per-frame exponential decay until speed drops below `0.4`.

#### Trackpad Mode EMA Jitter Filter & Dynamic Gain Curve
- Raw pointer deltas are filtered via an Exponential Moving Average (`EMA_ALPHA = 0.72`).
- Instantaneous finger velocity `rawV = hypot(rawDx, rawDy) / dt` (`dt` clamped to `[8, 50]` ms) is smoothed (`0.35 * rawV + 0.65 * smoothedV`) and mapped to a bounded acceleration gain:
  ```js
  gain = Math.min(0.95 * s * (1 + Math.min(smoothedV, 1.8) * 0.65), 2.2 * s)
  ```

### 3. OS-Native Input Execution (`input_controller.py`)

`InputController` abstracts OS differences behind a unified interface while preserving subpixel precision:

- **Subpixel Fractional Accumulators**: Native OS APIs expect integer pixel or wheel units, whereas touch inertia and EMA filtering emit floating-point deltas. `InputController` tracks `_accum_scroll_x`, `_accum_scroll_y`, `_accum_move_x`, and `_accum_move_y`, emitting integer `int()` steps once accumulated values cross `±1` and carrying over the fractional remainder. Scroll accumulators reset immediately upon direction reversal (`dx * accum < 0`) to eliminate deadzone drag.
- **Windows (`ctypes` + `user32.dll`)**:
  - Enables **Per-Monitor V2 DPI Awareness** (`SetProcessDpiAwarenessContext(-4)`) and binds the thread desktop (`OpenDesktopW("default")` / `SetThreadDesktop`).
  - Injects mouse motion, clicks, vertical/horizontal wheel ticks (`MOUSEEVENTF_WHEEL`, `MOUSEEVENTF_HWHEEL`), and extended/virtual keyboard keys (`KEYBDINPUT` + `MapVirtualKeyW`) directly via `SendInput`.
  - **Native Optical Pinch-to-Zoom**: Initializes 2-contact Windows Touch Injection (`InitializeTouchInjection(2, TOUCH_FEEDBACK_NONE)`). On `ps`, reads the cursor position (`GetCursorPos`) and screen dimensions (`GetSystemMetrics`), clamps an anchor point inside screen bounds, and injects two `POINTER_TOUCH_INFO` contacts via `InjectTouchInput`. `pu` scales contact separation smoothly (`1 + (scale - 1) * 1.5` for zoom-in; `max(0.06, 1 - (1 - scale) * 1.85)` for zoom-out). `pe` lifts the contacts (`POINTER_FLAG_UP`) and dispatches a zero-net `(±1, ±1)` `MOUSEEVENTF_MOVE` nudge so Windows immediately restores the visible cursor.
- **macOS (`Quartz` + `pynput`)**:
  - Uses `Quartz.CGEventCreateScrollWheelEvent` with pixel units (`kCGScrollEventUnitPixel = 0`) posted to `kCGHIDEventTap` for smooth pixel-level scrolling, falling back to `pynput` if Quartz is unavailable.
  - Uses `pynput.mouse.Controller` and `pynput.keyboard.Controller` for cursor movement, clicks, and keystrokes.
- **Linux (`pynput`)**:
  - Uses `pynput` for cross-platform scrolling (scaling pixel deltas by `1 / 40.0` into scroll units), cursor movement, mouse press/release/click, and keyboard key mapping.

---

## Dependencies

Declared in [`requirements.txt`](requirements.txt):

- `fastapi>=0.110.0` — Web & WebSocket framework
- `uvicorn[standard]>=0.28.0` — ASGI server with WebSocket protocol support
- `qrcode>=7.4.2` — Terminal ASCII QR code generation
- `pynput>=1.7.6` — Cross-platform mouse & keyboard control (primary on Linux, companion/fallback on macOS & Windows)
