---
title: WSL can't reach a port Windows bound to 127.0.0.1
type: lesson
date: 2026-11-29
source: browser-control debugging, 2026-11-29
areas: [computer]
---

# WSL can't reach a port Windows bound to 127.0.0.1

Edge's DevTools port (9222) listens on Windows' loopback, which WSL's `curl` cannot see. Probe it
with Windows `curl.exe` from WSL instead. Filed in the
[example project's errors](../../projects/example-project/ERRORS.md) too.

Areas: [Computer & tools](../../areas/computer.md)
