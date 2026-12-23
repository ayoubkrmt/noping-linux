"""A game that is already playing when it is attached. usage: session.py ADDRESS_BEFORE ADDRESS_AFTER GO_FILE"""
import os, socket, sys, time
before, after, go = sys.argv[1:]; S = "203.0.113.5"; bad = 0
def check(n, ok, x=""):
    global bad; bad += not ok; print("   ok  " if ok else "   FAIL", n, x, flush=True)
def tcp(): s = socket.create_connection((S, 7001), 5); s.settimeout(5); f = s.makefile("rb"); return s, f, f.read(15).decode().strip()
def echo(s, f, n=4096): d = os.urandom(n); s.sendall(d); return f.read(n) == d
def udp(u): u.settimeout(2); u.sendto(b"x", (S, 7010)); return u.recv(99)[:15].decode().strip()
s, f, who = tcp(); u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); check("starts on the normal internet", (who, udp(u)) == (before, before))
open(go + ".ready", "w").close()
while not os.path.exists(go): echo(s, f); time.sleep(0.05)
try: check("open tcp connection goes on undisturbed", echo(s, f, 1 << 18))
except OSError as e: check("open tcp connection goes on undisturbed", False, e)
try: w = udp(u); check("open udp socket keeps its address", w == before, w)
except OSError as e: check("open udp socket keeps its address", False, e)
u2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); w = tcp()[2], udp(u2); check("new connections go to NoPing", w == (after, after), w)
sys.exit(bool(bad))
