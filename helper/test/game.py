"""Plays the game. usage: game.py EXPECTED_ADDRESS [quick]   prints one line per check"""
import os, socket, sys, threading, time
want, quick = sys.argv[1], "quick" in sys.argv; S = "203.0.113.5"; bad = 0
def check(n, ok, x=""):
    global bad; bad += not ok; print("   ok  " if ok else "   FAIL", n, x, flush=True)
def stream(ip, mb):
    s = socket.create_connection((ip, 7001), 10); s.settimeout(20); f = s.makefile("rb"); who = f.read(15).decode().strip()
    d = os.urandom(mb << 20); t = time.perf_counter(); threading.Thread(target=lambda: (s.sendall(d), s.shutdown(1)), daemon=True).start()
    b = f.read(); return who, b == d, (mb * 16) / (time.perf_counter() - t)
who, ok, sp = stream(S, 1 if quick else 64); check("tcp", ok and who == want, f"seen from {who}, {sp:.0f} Mbit/s both ways added")
def ask(u, d, dst=None):
    t = time.perf_counter(); u.sendto(d, dst) if dst else u.send(d); b, a = u.recvfrom(65536); return b[:15].decode().strip(), b[15:] == d, a, time.perf_counter() - t
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(3); n = 50 if quick else 3000; lat = []; good = 0; whos = set()
for i in range(n):
    dst = (S, 7010) if i % 3 else ("203.0.113.6", 7011)
    try: w, ok, a, t = ask(u, i.to_bytes(4) + os.urandom(i % 1300), dst)
    except OSError: continue
    good += ok and a == dst; whos.add(w); lat.append(t)
lat.sort(); check("udp to two servers from one socket", good == n and whos == {want}, f"{good}/{n}, seen from {whos}, median {lat[len(lat)//2]*1e3:.2f} ms, 99% {lat[len(lat)*99//100]*1e3:.2f} ms" if lat else "nothing came back")
if not quick:
    c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); c.settimeout(3); c.connect((S, 7010))
    try: w, ok, a, t = ask(c, b"x" * 40); check("udp connected socket", ok and w == want, w)
    except OSError as e: check("udp connected socket", False, e)
    try: w, ok, a, t = ask(c, b""); check("udp empty packet", ok)
    except OSError as e: check("udp empty packet", False, e)
    big = os.urandom(9000)
    try: check("udp 9000-byte packet", ask(c, big)[1])
    except OSError as e: check("udp 9000-byte packet", False, e)
    res = []; th = [threading.Thread(target=lambda: res.append(stream(S, 1)[:2])) for _ in range(40)]; [t.start() for t in th]; [t.join(30) for t in th]
    check("40 tcp connections at once", res == [(want, True)] * 40, len(res))
    s = socket.create_connection((S, 7002), 5); s.settimeout(5); check("server closing is passed on", s.makefile("rb").read() == b"bye")
    check("local network left alone", stream("192.168.50.1", 1)[:2] == ("192.168.50.2", True))
    try: s = socket.create_connection((S, 7999), 5); s.settimeout(25); r = s.recv(1) == b""
    except OSError: r = True
    check("closed port ends the connection", r)
sys.exit(bool(bad))
