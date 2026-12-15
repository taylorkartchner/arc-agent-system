"""Find tabs that would freeze Playwright. Runs under Windows python, stdlib only.

usage: python cdp_probe.py <cdp_url>      (edge.py runs it before every driver)

connect_over_cdp attaches to every tab, so one frozen tab (a renderer stuck on a
bot-check script, or a page held by a "Leave site?" dialog) makes every connect
hang with no error. This asks each page tab to evaluate `1` over its own
websocket and prints one line per tab:

    OK   <id> <url>
    HUNG <id> <url>

Exit code 0 when every tab answered, 3 when any is HUNG.
"""

import base64
import json
import os
import socket
import struct
import sys
import threading
import urllib.parse
import urllib.request

TIMEOUT = 5.0


def ws_eval(ws_url):
    """True if the tab answers Runtime.evaluate within TIMEOUT seconds."""
    u = urllib.parse.urlparse(ws_url)
    s = socket.create_connection((u.hostname, u.port), timeout=TIMEOUT)
    try:
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\n"
                   "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                return False
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n", 1)[0]:
            return False
        buf = buf.split(b"\r\n\r\n", 1)[1]
        msg = json.dumps({"id": 1, "method": "Runtime.evaluate",
                          "params": {"expression": "1"}}).encode()
        mask = os.urandom(4)
        n = len(msg)
        head = b"\x81" + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n))
        s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(msg)))

        def need(k):
            nonlocal buf
            while len(buf) < k:
                chunk = s.recv(65536)
                if not chunk:
                    raise ConnectionError
                buf += chunk

        while True:  # read frames until the reply to id 1
            need(2)
            ln = buf[1] & 0x7F
            off = 2
            if ln == 126:
                need(4); ln = struct.unpack(">H", buf[2:4])[0]; off = 4
            elif ln == 127:
                need(10); ln = struct.unpack(">Q", buf[2:10])[0]; off = 10
            need(off + ln)
            payload, buf = buf[off:off + ln], buf[off + ln:]
            try:
                if json.loads(payload).get("id") == 1:
                    return True
            except ValueError:
                pass
    except (OSError, ConnectionError):
        return False
    finally:
        s.close()


def main():
    cdp = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:9222"
    tabs = [t for t in json.load(urllib.request.urlopen(cdp + "/json/list", timeout=TIMEOUT))
            if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
    result = {}
    threads = [threading.Thread(target=lambda t=t: result.__setitem__(
        t["id"], ws_eval(t["webSocketDebuggerUrl"]))) for t in tabs]
    for th in threads:
        th.start()
    for th in threads:
        th.join(TIMEOUT + 2)
    hung = False
    for t in tabs:
        ok = result.get(t["id"], False)
        hung |= not ok
        print(f"{'OK  ' if ok else 'HUNG'} {t['id']} {t['url'][:120]}")
    sys.exit(3 if hung else 0)


if __name__ == "__main__":
    main()
