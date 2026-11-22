"""
ScrollPad Server
Lightweight, zero-bloat local remote-scroll server for reading manhwa and web novels.
Binds to 0.0.0.0:8000 (with auto-detection/fallback if 8000 is occupied by Docker),
detects active LAN IPv4, displays ASCII QR code, and handles WebSockets.
"""

import argparse
import asyncio
from contextlib import asynccontextmanager
import io
import json
import logging
import os
from pathlib import Path
import socket
import sys

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import qrcode
import uvicorn

from input_controller import InputController

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("scrollpad.server")

# Input controller instance
input_controller = InputController()

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_HTML = STATIC_DIR / "index.html"

# Global state
ACTIVE_PORT = 8000


def get_lan_ip() -> str:
    """Detects active local LAN IPv4 address using UDP socket probe."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        # 8.8.8.8:80 does not send actual packets; kernel picks the outgoing interface IP
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def get_available_port(preferred_port: int = 8000, force: bool = False) -> int:
    """Checks if preferred port is free; if occupied, finds next available port."""
    if force:
        return preferred_port

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        if s.connect_ex(("127.0.0.1", preferred_port)) != 0:
            return preferred_port

    # Port is occupied by another service (e.g. Docker container)
    for candidate in [8008, 8080, 8888, 5000, 9000]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", candidate)) != 0:
                print(f"\n⚠️  [Note] Port {preferred_port} is already in use by another service (e.g. Docker).")
                print(f"👉 Auto-selected open port: {candidate} (To use {preferred_port}, stop the conflicting service)")
                return candidate

    return preferred_port


def print_startup_banner(lan_ip: str, port: int):
    """Prints pairing URL and ASCII QR code to terminal."""
    url = f"http://{lan_ip}:{port}"
    local_url = f"http://127.0.0.1:{port}"

    print("\n" + "=" * 58)
    print("   📱 ScrollPad - Wireless Remote Scroll for Manhwa   ")
    print("=" * 58)
    print(f"\n  Scan the QR code below on your phone to connect:\n")

    try:
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        # Print invert=True for dark terminal backgrounds
        qr.print_ascii(invert=True)
    except Exception as e:
        logger.warning(f"Could not render ASCII QR code: {e}")

    print("\n" + "-" * 58)
    print(f"  • Phone URL (LAN):  \033[1;32m{url}\033[0m")
    print(f"  • Local Laptop:     {local_url}")
    print(f"  • OS Input Engine:  {input_controller.os_name}")
    print("-" * 58 + "\n")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    lan_ip = get_lan_ip()
    print_startup_banner(lan_ip, port=ACTIVE_PORT)
    yield
    # Shutdown
    logger.info("ScrollPad server shutting down...")


app = FastAPI(title="ScrollPad", lifespan=lifespan)

# Mount static folder
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=FileResponse)
async def serve_index():
    """Serves the single-page ScrollPad mobile interface."""
    if INDEX_HTML.exists():
        return FileResponse(INDEX_HTML)
    return HTMLResponse("<h3>ScrollPad: static/index.html not found.</h3>", status_code=404)


@app.get("/api/info")
async def get_info():
    """Returns connection information and engine status."""
    lan_ip = get_lan_ip()
    return {
        "app": "ScrollPad",
        "lan_ip": lan_ip,
        "port": ACTIVE_PORT,
        "url": f"http://{lan_ip}:{ACTIVE_PORT}",
        "os": input_controller.os_name,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint receiving lightweight input frames:
      - Scroll:       {"t": "s", "dy": -18, "dx": 0}
      - Move:         {"t": "m", "dx": 4, "dy": -2}
      - Click:        {"t": "c", "b": "left", "d": false}
      - Mouse Down:   {"t": "md", "b": "left"}
      - Mouse Up:     {"t": "mu", "b": "left"}
      - Key:          {"t": "k", "k": "left"}
      - Pinch Start:  {"t": "ps"}
      - Pinch Update: {"t": "pu", "s": 1.25}
      - Pinch End:    {"t": "pe"}
      - Ping:         {"t": "p"}
    """
    await websocket.accept()
    client_host = websocket.client.host if websocket.client else "unknown"
    logger.info(f"Phone connected via WebSocket from {client_host}")

    mouse_button_held = False

    try:
        while True:
            raw_data = await websocket.receive_text()
            if not raw_data:
                continue

            try:
                data = json.loads(raw_data)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("t")

            # 1. Scroll frame
            if msg_type == "s":
                dy = float(data.get("dy", 0.0))
                dx = float(data.get("dx", 0.0))
                if dy != 0.0 or dx != 0.0:
                    input_controller.scroll(dx=dx, dy=dy)

            # 2. Trackpad move frame
            elif msg_type == "m":
                dx = float(data.get("dx", 0.0))
                dy = float(data.get("dy", 0.0))
                if dx != 0.0 or dy != 0.0:
                    input_controller.move(dx=dx, dy=dy)

            # 3. Mouse click
            elif msg_type == "c":
                button = str(data.get("b", "left"))
                double = bool(data.get("d", False))
                input_controller.click(button=button, double=double)

            # 4. Mouse down (press & hold)
            elif msg_type == "md":
                button = str(data.get("b", "left"))
                input_controller.mouse_down(button=button)
                if button == "left":
                    mouse_button_held = True

            # 5. Mouse up (release)
            elif msg_type == "mu":
                button = str(data.get("b", "left"))
                input_controller.mouse_up(button=button)
                if button == "left":
                    mouse_button_held = False

            # 6. Keystroke
            elif msg_type == "k":
                key_name = str(data.get("k", ""))
                if key_name:
                    input_controller.key_down(key_name)
                    await asyncio.sleep(0.035)
                    input_controller.key_up(key_name)

            # 7. Pinch-to-zoom lifecycle
            elif msg_type == "ps":
                input_controller.pinch_start()

            elif msg_type == "pu":
                scale = float(data.get("s", 1.0))
                input_controller.pinch_update(scale)

            elif msg_type == "pe":
                input_controller.pinch_end()

            # 8. Heartbeat ping
            elif msg_type == "p":
                await websocket.send_text('{"t":"pong"}')

    except WebSocketDisconnect:
        logger.info(f"Phone disconnected ({client_host})")
    except Exception as e:
        logger.error(f"WebSocket error ({client_host}): {e}")
    finally:
        if mouse_button_held:
            input_controller.mouse_up("left")
            mouse_button_held = False
        input_controller.pinch_end()


def main():
    global ACTIVE_PORT
    parser = argparse.ArgumentParser(description="ScrollPad Server")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")), help="Port to bind (default 8000)")
    parser.add_argument("--force-port", action="store_true", help="Force binding to requested port even if in use")
    args = parser.parse_args()

    ACTIVE_PORT = get_available_port(args.port, force=args.force_port)

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=ACTIVE_PORT,
        log_level="info",
    )


if __name__ == "__main__":
    main()
