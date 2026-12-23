#!/usr/bin/env python3
"""Runs inside NoPing's private network: hands the relay outside a connection to the capture library.

usage: broker.py SOCKET
Each client of the unix socket gets one byte: "+" with a connected socket attached, or "-". The only
address it ever connects to is the library's own, 127.0.0.1:47800.
"""
import os, socket, sys

path = sys.argv[1]
if os.path.exists(path): os.unlink(path)
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
os.umask(0o177)
server.bind(path); server.listen(64)
while True:
    c, _ = server.accept()
    with c:
        c.settimeout(2)
        try:
            with socket.create_connection(("127.0.0.1", 47800), 2) as s:
                s.setblocking(True)
                socket.send_fds(c, [b"+"], [s.fileno()])
        except OSError:
            try: c.sendall(b"-")
            except OSError: pass
