import os, socket, struct, threading, time, hashlib
def tcp_echo(port, tag):
    s = socket.create_server(("127.0.0.1", port))
    def one(c):
        c.sendall(tag)
        while d := c.recv(65536): c.sendall(d)
        c.shutdown(socket.SHUT_WR)
    def loop():
        while True: threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
def udp_echo(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", port))
    def loop():
        while True: d, a = s.recvfrom(65536); s.sendto(d[::-1], a)
    threading.Thread(target=loop, daemon=True).start()
def relay(line):
    for _ in range(60):
        try: s = socket.create_connection(("127.0.0.1", 47800)); break
        except OSError: time.sleep(.1)
    s.settimeout(8); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    f = s.makefile("rb"); s.sendall(line.encode() + b"\n"); return s, f, f.readline().decode().strip()
for p, t in ((7001, b"1"), (7002, b"2"), (7003, b"3")): tcp_echo(p, t)
udp_echo(7010); bad = 0
def check(name, ok, extra=""):
    global bad; bad += not ok; print("ok  " if ok else "FAIL", name, extra, flush=True)
def stream(port, tag, mb, exe="TestGame.exe"):
    s, f, r = relay(f"tcp {exe} 127.0.0.1 {port}")
    data = os.urandom(mb << 20); got = f.read(1)
    threading.Thread(target=s.sendall, args=(data,), daemon=True).start()
    back = f.read(len(data)); return r, got == tag and back == data
r, ok = stream(7001, b"2", 8); check("tcp redirected by NoPing, 8 MB both ways", ok and r == "ok 127.0.0.1 7002", r)
r, ok = stream(7003, b"3", 4); check("tcp left alone", ok and r == "ok 127.0.0.1 7003", r)
r, ok = stream(7001, b"2", 1, "Test%20Game%20Two.exe"); check("name with spaces", ok, r)
res = []; th = [threading.Thread(target=lambda: res.append(stream(7001, b"2", 1)[1])) for _ in range(12)]
[t.start() for t in th]; [t.join(15) for t in th]; check("12 connections at once", res == [True] * 12)
s, f, r = relay("tcp TestGame.exe 127.0.0.1 7999"); check("refused connection is reported", r == "err", r)
s, f, r = relay("tcp ../evil.exe 127.0.0.1 7001"); check("bad game name refused", r == "err", r)
s, f, r = relay("udp TestGame.exe"); n = 2000; lost = 0; lat = []
for i in range(n):
    d = struct.pack("!I", i) + os.urandom(i % 1200); t = time.perf_counter()
    s.sendall(struct.pack("!H4sH", len(d), socket.inet_aton("127.0.0.1"), 7010) + d)
    ln, ip, port = struct.unpack("!H4sH", f.read(8)); lat.append(time.perf_counter() - t)
    lost += f.read(ln) != d[::-1] or port != 7010
lat.sort(); check("udp 2000 datagrams", r == "ok" and not lost, f"round trip median {lat[n//2]*1e3:.2f} ms, 99% {lat[n*99//100]*1e3:.2f} ms")
print("ALL PASSED" if not bad else f"{bad} FAILED")
