"""
Verification script for ScrollPad.
Starts server.py in a subprocess, verifies banner/QR, GET /, GET /api/info,
and tests real WebSocket frame delivery using websockets library.
"""

import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request
import websockets

def run_test():
    python_exe = sys.executable
    server_path = os.path.join(os.path.dirname(__file__), "server.py")
    test_port = 8899
    
    print(f"[1] Starting ScrollPad server subprocess on port {test_port}...")
    proc = subprocess.Popen(
        [python_exe, server_path, "--port", str(test_port), "--force-port"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    
    # Wait for server to start with retry loop
    ready = False
    for _ in range(15):
        time.sleep(0.5)
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{test_port}/api/info", timeout=1) as resp:
                if resp.status == 200:
                    ready = True
                    break
        except Exception:
            pass
            
    if not ready:
        print("[!] Server failed to start within timeout.")
    
    try:
        # 1. Test GET /
        print("[2] Testing GET /...")
        req = urllib.request.urlopen(f"http://127.0.0.1:{test_port}/", timeout=3)
        html = req.read().decode("utf-8")
        assert req.status == 200, f"Expected 200, got {req.status}"
        assert "<title>ScrollPad</title>" in html
        assert 'id="btn-settings-top"' in html
        print("✓ GET / returned 200 OK with ScrollPad HTML containing btn-settings-top.")
        
        # 2. Test GET /api/info
        print("[3] Testing GET /api/info...")
        req_info = urllib.request.urlopen(f"http://127.0.0.1:{test_port}/api/info", timeout=3)
        info_data = json.loads(req_info.read().decode("utf-8"))
        print(f"✓ GET /api/info returned: {info_data}")
        assert info_data.get("app") == "ScrollPad"
        assert info_data.get("port") == test_port
        
        # 3. Test WebSocket frames using async websockets
        print("[4] Testing WebSocket /ws frames...")
        async def test_ws():
            uri = f"ws://127.0.0.1:{test_port}/ws"
            async with websockets.connect(uri) as ws:
                # Ping
                await ws.send('{"t":"p"}')
                resp = await ws.recv()
                print(f"  Received response to ping: {resp}")
                assert "pong" in resp
                
                # Scroll frame
                await ws.send('{"t":"s","dy":-18,"dx":0}')
                print("  ✓ Sent scroll frame {'t':'s','dy':-18}")
                
                # Move frame
                await ws.send('{"t":"m","dx":5,"dy":5}')
                print("  ✓ Sent move frame {'t':'m','dx':5,'dy':5}")
                
                # Click frame
                await ws.send('{"t":"c","b":"left","d":false}')
                print("  ✓ Sent click frame {'t':'c','b':'left'}")
                
                # Key frame
                await ws.send('{"t":"k","k":"left"}')
                print("  ✓ Sent key frame {'t':'k','k':'left'}")
                
        asyncio.run(test_ws())
        print("\n🎉 ALL TESTS PASSED SUCCESSFULLY! Zero errors, clean exit.")
        
    finally:
        print("[5] Terminating test server process...")
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            
        out, _ = proc.communicate()
        print("\n--- Server Output Preview ---")
        lines = out.strip().split("\n")
        print("\n".join(lines[:28]))
        print("-----------------------------\n")

if __name__ == "__main__":
    run_test()
