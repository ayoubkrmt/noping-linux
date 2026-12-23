"""Stands in for NoPing and its library: same protocol on 127.0.0.1:47800, goes out from 192.168.50.3."""
import socket, struct, threading
OUT = ("192.168.50.3", 0)
def rd(f, n):
    b = f.read(n)
    if len(b) < n: raise OSError
    return b
def copy(a, b):
    try:
        while d := a.recv(262144): b.sendall(d)
        b.shutdown(socket.SHUT_WR)
    except OSError: a.close(); b.close()
def client(c):
    f = c.makefile("rb", buffering=0); line = b""
    while not line.endswith(b"\n"): line += rd(f, 1)
    q = line.decode().split(); print(q, flush=True)
    if q[0] == "games": c.sendall(b"ok testgame.exe|two words.exe\n"); c.close(); return
    if "refuseme.exe" in q[1]: c.sendall(b"err\n"); return
    if q[0] == "tcp":
        try: s = socket.create_connection((q[2], int(q[3])), 5, OUT); s.settimeout(None)
        except OSError: c.sendall(b"err\n"); return
        c.sendall(b"ok 127.0.0.1 43567\n"); threading.Thread(target=copy, args=(s, c), daemon=True).start(); copy(c, s)
    else:
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(OUT); c.sendall(b"ok\n"); f = c.makefile("rb")
        def back():
            while True:
                d, a = u.recvfrom(65536); c.sendall(struct.pack("!H4sH", len(d), socket.inet_aton(a[0]), a[1]) + d)
        threading.Thread(target=back, daemon=True).start()
        try:
            while True:
                n, ip, p = struct.unpack("!H4sH", rd(f, 8)); u.sendto(rd(f, n) if n else b"", (socket.inet_ntoa(ip), p))
        except OSError: pass
def safe(c):
    try: client(c)
    except OSError: pass
s = socket.create_server(("127.0.0.1", 47800), backlog=64)
while True: threading.Thread(target=safe, args=(s.accept()[0],), daemon=True).start()
