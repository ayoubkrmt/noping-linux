"""Ask a Path of Exile update server for its patch address: directly, then through NoPing.
usage: probe.py IP PORT HEXREQUEST EXE   (run inside NoPing's network namespace)"""
import socket, sys, time
ip, port, req, exe = sys.argv[1], int(sys.argv[2]), bytes.fromhex(sys.argv[3]), sys.argv[4]
def conns():
    out = set()
    for l in open("/proc/net/tcp").read().splitlines()[1:]:
        f = l.split(); a, p = f[2].split(":"); st = f[3]
        if st in ("01", "02"): out.add((socket.inet_ntoa(bytes.fromhex(a)[::-1]), int(p, 16)))
    return out
def udp_n(): return len(open("/proc/net/udp").read().splitlines()) - 1
def ask(f, s, t0, label):
    s.sendall(req); s.settimeout(8)
    try: d = f.read1(4096)
    except OSError as e: d = b""; print(label, "no answer:", e)
    print(f"{label}: {len(d)} bytes back, {1e3*(time.perf_counter()-t0):.0f} ms; text: {d[-160:].decode('utf-16le','ignore').encode('ascii','ignore').decode()!r}")
    return d
t = time.perf_counter(); s = socket.create_connection((ip, port), 6); print(f"direct: connected in {1e3*(time.perf_counter()-t):.0f} ms")
a = ask(s.makefile("rb"), s, time.perf_counter(), "direct"); s.close()
before = conns()
t = time.perf_counter(); s = socket.create_connection(("127.0.0.1", 47800), 6); f = s.makefile("rb"); s.settimeout(12)
s.sendall(f"tcp {exe} {ip} {port}\n".encode()); print("library answered:", f.readline().decode().strip(), f"({1e3*(time.perf_counter()-t):.0f} ms)")
b = ask(f, s, time.perf_counter(), "NoPing")
new = {c for c in conns() - before if c[0] != "127.0.0.1"}
print("same answer both ways:", bool(a) and a == b); print("new outside connections while going through NoPing:", sorted(new)); print("direct connection to the game server among them:", (ip, port) in new)
