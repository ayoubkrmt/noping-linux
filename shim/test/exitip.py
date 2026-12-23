"""Which public address does the outside see: directly, and through NoPing? Home address is never printed.
usage: exitip.py EXE   (run inside NoPing's network namespace)"""
import os, re, socket, struct, sys, time
EXE = sys.argv[1]; SHIM = ("127.0.0.1", 47800); home = set()
def show(ip): return "HOME ADDRESS" if ip in home else ip
def http(f, s, host):
    s.settimeout(8); s.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nUser-Agent: curl/8\r\nConnection: close\r\n\r\n".encode())
    m = re.findall(rb"\b\d+\.\d+\.\d+\.\d+\b", f.read().split(b"\r\n\r\n", 1)[-1]); return m[0].decode() if m else None
def stun_req(): t = os.urandom(12); return struct.pack("!HHI", 1, 0, 0x2112A442) + t, t
def stun_ip(d):
    i = 20
    while i + 4 <= len(d):
        t, l = struct.unpack("!HH", d[i:i+4])
        if t == 0x20: return socket.inet_ntoa(struct.pack("!I", struct.unpack("!I", d[i+8:i+12])[0] ^ 0x2112A442))
        i += 4 + l + (-l % 4)
def tcp(host):
    ip = socket.gethostbyname(host)
    s = socket.create_connection((ip, 80), 6); a = http(s.makefile("rb"), s, host); home.add(a)
    s = socket.create_connection(SHIM, 6); s.settimeout(12); f = s.makefile("rb")
    s.sendall(f"tcp {EXE} {ip} 80\n".encode()); r = f.readline().decode().strip()
    return a, r, http(f, s, host) if r.startswith("ok") else None
def rd(f, n):
    b = f.read(n)
    if len(b) < n: raise OSError("closed")
    return b
def udp(host, port, n=10):
    ip = socket.gethostbyname(host); u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(3); dt = []; nt = []; seen = None; frm = None
    for _ in range(n):
        q, _t = stun_req(); t = time.perf_counter(); u.sendto(q, (ip, port))
        try: home.add(stun_ip(u.recv(2048))); dt.append(1e3*(time.perf_counter()-t))
        except OSError: pass
    s = socket.create_connection(SHIM, 6); s.settimeout(4); f = s.makefile("rb"); s.sendall(f"udp {EXE}\n".encode()); r = f.readline().decode().strip(); err = ""
    for _ in range(n if r == "ok" else 0):
        q, tid = stun_req(); t = time.perf_counter(); s.sendall(struct.pack("!H4sH", len(q), socket.inet_aton(ip), port) + q)
        try:
            l, a, p = struct.unpack("!H4sH", rd(f, 8)); d = rd(f, l); nt.append(1e3*(time.perf_counter()-t)); seen = stun_ip(d); frm = f"{socket.inet_ntoa(a)}:{p}"
        except OSError as e: err = str(e); break
    med = lambda x: f"{sorted(x)[len(x)//2]:.0f} ms" if x else "-"
    print(f"UDP {host} {ip}:{port}: direct {len(dt)}/{n} median {med(dt)}; library {r}; NoPing {len(nt)}/{n} median {med(nt)}; seen as {show(seen)}; reply labelled from {frm} {err}")
for h in ("api.ipify.org", "checkip.amazonaws.com"):
    try: a, r, b = tcp(h); print(f"TCP {h}: direct ok={bool(a)}; library {r}; through NoPing seen as {show(b)}")
    except OSError as e: print("TCP", h, "failed:", e)
for h, p in (("stun.l.google.com", 19302), ("stun.cloudflare.com", 3478)):
    try: udp(h, p)
    except OSError as e: print("UDP", h, "failed:", e)
