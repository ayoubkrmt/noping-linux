#!/usr/bin/python3 -I
"""Sends the internet connections of chosen games through NoPing. Runs as a systemd service, as the
user, with one extra right (CAP_NET_ADMIN).

A game is chosen by its cgroup. A Steam game is taken in by itself when it starts while NoPing is
connected for it; noping-game asks for any other over the control socket. nftables then hands this
program the game's IPv4 connections to public addresses:
  TCP  redirected here; the original address comes from SO_ORIGINAL_DST
  UDP  marked, routed to lo and given to a transparent socket; replies are sent from the server's address
Each one goes to the capture library inside NoPing's private network (broker.py passes the connection
out), together with the .exe name of the program that owns it. NoPing decides by that name. When NoPing
is not running, or refuses, the connection goes out directly.

The rules exist only while a chosen game runs. Local and private addresses are never touched.
"""
import argparse, asyncio, collections, functools, ipaddress, json, os, re, signal, socket, struct, subprocess, sys, time

TCP_PORT, UDP_PORT, MARK, TABLE, PRIO = 47801, 47802, 0x4E50, 4750, 5100
SO_ORIGINAL_DST, IP_TRANSPARENT, IP_RECVORIGDSTADDR = 80, 19, 20
CG = "/sys/fs/cgroup"
PRIVATE = ["0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
           "192.168.0.0/16", "224.0.0.0/3"]
NETS = [ipaddress.ip_network(n) for n in PRIVATE]
CHUNK = 256 * 1024
YOUNG = 20      # seconds; a game that has run longer is not switched over by itself, it would change address mid-game

captured = {}   # cgroup path -> inode of its directory
older = {}      # cgroup path -> UDP ports that were open before the capture; they stay on the normal internet
recent = collections.deque(maxlen=200)
live = {}       # id -> entry of recent
state_off = None
seq = 0

def log(*a): print(*a, flush=True)
def public(ip): a = ipaddress.ip_address(ip); return not any(a in n for n in NETS)

# ---- firewall rules ----
def run(*cmd, text=None, check=True):
    r = subprocess.run(cmd, input=text, text=True, capture_output=True)
    if check and r.returncode: raise RuntimeError(f"{cmd[0]}: {r.stderr.strip()[:300]}")
    return r

def ruleset():
    out = "table ip noping {}\ndelete table ip noping\n"
    if not captured: return out
    m = {p: f'ip daddr != {{ {", ".join(PRIVATE)} }} socket cgroupv2 level {p.count("/")} "{p[1:]}"' for p in captured}
    keep = lambda p: f'udp sport != {{ {", ".join(map(str, sorted(older[p])))} }} ' if older.get(p) else ""
    tcp = "\n".join(f"    tcp flags & (syn | ack) == syn {x} counter redirect to :{TCP_PORT}" for x in m.values())
    udp = "\n".join(f"    meta l4proto udp {keep(p)}{x} counter meta mark set {MARK:#x}" for p, x in m.items())
    return out + f"""table ip noping {{
  chain game_tcp {{
    type nat hook output priority -100;
{tcp}
  }}
  chain game_udp {{
    type route hook output priority -150;
{udp}
  }}
  chain game_udp_in {{
    type filter hook prerouting priority -150;
    iif lo meta l4proto udp meta mark {MARK:#x} tproxy to 127.0.0.1:{UDP_PORT} accept
  }}
}}
"""

def apply():
    # nft refuses a group that no longer exists: drop ended games first, again if one ends meanwhile
    for last in (False, True):
        for p in [p for p in captured if not os.path.isdir(CG + p)]: del captured[p]
        try: return run("nft", "-f", "-", text=ruleset())
        except RuntimeError:
            if last: raise
def cleanup():
    run("nft", "-f", "-", text="table ip noping {}\ndelete table ip noping\n", check=False)
    run("ip", "rule", "del", "priority", str(PRIO), "fwmark", hex(MARK), "lookup", str(TABLE), check=False)
    run("ip", "route", "flush", "table", str(TABLE), check=False)
def prepare():
    cleanup()
    run("ip", "rule", "add", "priority", str(PRIO), "fwmark", hex(MARK), "lookup", str(TABLE))
    run("ip", "route", "add", "local", "0.0.0.0/0", "dev", "lo", "table", str(TABLE))

def valid(path):
    return bool(re.fullmatch(rf"/user\.slice/user-{opt.uid}\.slice(/[\w@.:\\-]+)+\.scope", path)) and ".." not in path

def populated(path):
    try:
        with open(f"{CG}{path}/cgroup.events") as f: return "populated 1" in f.read()
    except OSError: return False

def off(): return bool(state_off and os.path.exists(state_off))

def capture(path):
    if not valid(path): return "not a program group of this user"
    if off(): return "switched off (noping-game on)"
    try: ino = os.stat(CG + path).st_ino
    except OSError: return "no such program group"
    if captured.get(path) != ino:
        captured[path] = ino; older[path] = open_ports(path)
        try: apply()
        except RuntimeError as e:
            captured.pop(path, None); log("capture failed:", e)
            try: apply()
            except RuntimeError: captured.clear(); apply()
            return str(e).splitlines()[0]
        if path not in captured: return "the program has already ended"
        log("capturing", path.rsplit("/", 1)[-1])
    return "ok"

def release(paths):
    paths = [p for p in paths if p in captured]
    for p in paths: del captured[p]; log("released", p.rsplit("/", 1)[-1])
    if paths: apply()

# ---- which program owns a socket ----
def sockets(proto):
    out = {}
    with open(f"/proc/net/{proto}") as f:
        next(f)
        for l in f:
            c = l.split(); a, p = c[1].split(":")
            out.setdefault(int(p, 16), []).append((socket.inet_ntoa(struct.pack("=I", int(a[-8:], 16))), c[9]))
    return out

def open_ports(path):
    """the UDP ports a program group has open now"""
    mine = set()
    for pid in pids([path]):
        try:
            with os.scandir(f"/proc/{pid}/fd") as fds:
                for fd in fds:
                    try: mine.add(os.readlink(fd.path))
                    except OSError: pass
        except OSError: pass
    return {port for proto in ("udp", "udp6") for port, l in sockets(proto).items() if any(f"socket:[{i}]" in mine for _, i in l)}

def pids(paths=None):
    for path in list(captured) if paths is None else paths:
        for d, _, _ in os.walk(CG + path):
            try:
                with open(d + "/cgroup.procs") as f: yield from (int(x) for x in f)
            except OSError: pass

def exe_name(pid):
    """The name NoPing knows the program by: NOPING_EXE if set, else the .exe on its command line."""
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            for e in f.read().split(b"\0"):
                if e.startswith(b"NOPING_EXE="): name = e[11:].decode(); break
            else: name = None
        with open(f"/proc/{pid}/cmdline", "rb") as f: cmd = f.read().decode(errors="replace")
    except OSError: return None
    m = re.search(r'([^\\/:*?"<>|\0]+\.exe)', cmd, re.I)
    name = name or (m and m[1])
    return name if name and re.fullmatch(r'[^\\/:*?"<>|%\x00-\x1f]{1,48}', name) and name.isascii() else None

# ---- Steam games, taken in by themselves ----
def steam_games():
    d = f"/user.slice/user-{opt.uid}.slice/user@{opt.uid}.service/app.slice"
    try: return [f"{d}/{n}" for n in os.listdir(CG + d) if re.fullmatch(rf"app-steam-app{opt.appid}-\d+\.scope", n)]
    except OSError: return []

def age(pid):
    try:
        with open(f"/proc/{pid}/stat") as f: start = int(f.read().rpartition(")")[2].split()[19])
    except (OSError, ValueError, IndexError): return 1e9
    return time.clock_gettime(time.CLOCK_BOOTTIME) - start / os.sysconf("SC_CLK_TCK")

def names(path, limit=1e9): return {n for n in (exe_name(p) for p in pids([path]) if age(p) < limit) if n}

def connected():
    """the program names NoPing is connected for, in lower case; None when it is not running"""
    try:
        with ask_broker() as s:
            s.settimeout(3); s.sendall(b"games\n")
            with s.makefile(encoding="utf-8", errors="replace") as f: a = f.readline().rstrip("\n")
    except OSError: return None
    return {n.lower() for n in a[3:].split("|") if n} if a.startswith("ok ") else set()

async def watch():
    while True:
        await asyncio.sleep(0.5)
        try:
            if off(): continue
            new = {p: n for p in steam_games() if p not in captured and (n := names(p, YOUNG))}
            if not new or not (want := await loop.run_in_executor(None, connected)): continue
            for p, n in new.items():
                if hit := [x for x in n if x.lower() in want]: log("game started:", hit[0]); capture(p)
        except (OSError, RuntimeError) as e: log("watch:", e)

def too_late():
    """running Steam games that NoPing is connected for, but that started before that"""
    want = connected() or ()
    return sorted({x for p in steam_games() if p not in captured for x in names(p) if x.lower() in want}), sorted(want)

def wire(exe): return exe.replace(" ", "%20")  # the library splits its request line at spaces

def holder(proto, ip, port):
    """-> (name of the program that holds a connection, its game's group if only wineserver holds it so far)"""
    want = {f"socket:[{i}]" for a, i in sockets(proto).get(port, []) if a in (ip, "0.0.0.0") and i != "0"}
    group = None
    for path in list(captured) if want else ():
        for pid in pids([path]):
            try:
                with open(f"/proc/{pid}/comm") as f: server = f.read().startswith("wineserver")
                with os.scandir(f"/proc/{pid}/fd") as fds: links = [fd.path for fd in fds]
            except OSError: continue
            for l in links:
                try:
                    if os.readlink(l) not in want: continue
                except OSError: continue
                if server: group = path
                elif name := exe_name(pid): return name, None
                break
    return None, group

def owner(proto, ip, port):
    # Wine opens connections in wineserver; the game itself holds one only once it has used it, which can
    # be much later (Path of Exile 2). Then it is taken for the program NoPing is connected for.
    for _ in range(8):
        name, group = holder(proto, ip, port)
        if name or not group: return name
        time.sleep(0.01)
    want = connected() or ()
    return next((n for n in names(group) if n.lower() in want), None)

# ---- connections ----
def note(proto, exe, dst):
    global seq
    seq += 1
    e = dict(id=seq, time=time.strftime("%H:%M:%S"), proto=proto, exe=exe or "?", to=dst, via="...", up=0, down=0, open=True)
    recent.append(e); live[seq] = e
    return e
def done(e): e["open"] = False; live.pop(e["id"], None)
def went(e, via): e["via"] = via; log(e["proto"], e["exe"], e["to"], "->", via)

def ask_broker():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
        c.settimeout(4)
        c.connect(opt.broker)
        data, fds, _, _ = socket.recv_fds(c, 1, 1)
        if data != b"+" or not fds: raise ConnectionError("the library is not ready")
        return socket.socket(fileno=fds[0])

async def library(request):
    """-> (reader, writer, answer); OSError when NoPing cannot take it"""
    s = await loop.run_in_executor(None, ask_broker)
    s.setblocking(False); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    r, w = await asyncio.open_connection(sock=s, limit=CHUNK)
    try:
        w.write(request.encode() + b"\n")
        a = (await asyncio.wait_for(r.readline(), 15)).decode().split()
        if not a or a[0] != "ok": raise ConnectionError("NoPing could not connect")
        return r, w, a
    except BaseException as e:
        w.close()
        raise ConnectionError("no answer from NoPing") if isinstance(e, TimeoutError) else e

async def pump(r, w, e, key):
    try:
        while d := await r.read(CHUNK):
            e[key] += len(d); w.write(d); await w.drain()
        w.write_eof()
    except OSError:
        w.close(); r._transport.close() if r._transport else None

async def on_tcp(gr, gw):
    g = gw.get_extra_info("socket"); e = None; w = None
    try:
        raw = g.getsockopt(socket.IPPROTO_IP, SO_ORIGINAL_DST, 16)
        port, ip = struct.unpack("!H", raw[2:4])[0], socket.inet_ntoa(raw[4:8])
        if not public(ip): return
        g.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        exe = await loop.run_in_executor(None, owner, "tcp", *gw.get_extra_info("peername")[:2])
        e = note("tcp", exe, f"{ip}:{port}")
        why = "program name unknown"
        if exe:
            try:
                r, w, a = await library(f"tcp {wire(exe)} {ip} {port}")
                went(e, "normal internet (not carried by NoPing)" if a[1:3] == [ip, str(port)] else "NoPing")
            except OSError as x: why = str(x) if isinstance(x, ConnectionError) and x.errno is None else "NoPing is not running"
        if not w:
            r, w = await asyncio.wait_for(asyncio.open_connection(ip, port, limit=CHUNK), 20)
            w.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            went(e, f"normal internet ({why})")
        await asyncio.gather(pump(gr, w, e, "up"), pump(r, gw, e, "down"))
    except (OSError, TimeoutError) as x:
        if e and e["via"] == "...": went(e, f"failed: {x or 'timeout'}")
    finally:
        if e: done(e)
        for x in (gw, w):
            if x: x.close()

class Udp:
    """One socket of a game."""
    all = {}
    replies = collections.OrderedDict()

    def __init__(self, src):
        self.src, self.queue, self.w, self.sock, self.e, self.closed = src, [], None, None, None, False
        self.task = loop.create_task(self.start())

    async def start(self):
        try:
            exe = await loop.run_in_executor(None, owner, "udp", *self.src)
            self.e = note("udp", exe, "%s:%d" % self.queue[0][0]); why = "program name unknown"
            if exe:
                try:
                    r, self.w, _ = await library(f"udp {wire(exe)}")
                    went(self.e, "handed to NoPing")
                except OSError as x: why = str(x) if isinstance(x, ConnectionError) and x.errno is None else "NoPing is not running"
            if not self.w:
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.sock.setblocking(False)
                self.sock.bind(("0.0.0.0", 0)); loop.add_reader(self.sock, self.direct)
                went(self.e, f"normal internet ({why})")
            q, self.queue = self.queue, None
            for dst, d in q: self.send(dst, d)
            if self.w:
                while True:
                    n, ip, port = struct.unpack("!H4sH", await r.readexactly(8))
                    self.reply((socket.inet_ntoa(ip), port), await r.readexactly(n) if n else b"")
        except (OSError, asyncio.IncompleteReadError): pass
        finally:
            if not self.sock: self.close()

    def send(self, dst, d):
        if self.queue is not None:
            if len(self.queue) < 256: self.queue.append((dst, d))
            return
        self.e["up"] += len(d)
        if self.w:
            if self.w.transport.get_write_buffer_size() < 1 << 20:  # late packets are worse than lost ones
                self.w.write(struct.pack("!H4sH", len(d), socket.inet_aton(dst[0]), dst[1]) + d)
        elif self.sock:
            try: self.sock.sendto(d, dst)
            except OSError: pass

    def direct(self):
        try:
            for _ in range(64): d, a = self.sock.recvfrom(65536); self.reply(a, d)
        except OSError: pass

    def reply(self, frm, d):
        s = Udp.replies.pop(frm, None)
        try:
            if not s:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setblocking(False)
                s.setsockopt(socket.IPPROTO_IP, IP_TRANSPARENT, 1); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(frm)
                if len(Udp.replies) >= 256: Udp.replies.popitem(last=False)[1].close()
            Udp.replies[frm] = s
            s.sendto(d, self.src); self.e["down"] += len(d)
        except OSError: pass

    def close(self):
        if self.closed: return
        self.closed = True
        if Udp.all.get(self.src) is self: del Udp.all[self.src]
        if self.sock: loop.remove_reader(self.sock); self.sock.close()
        if self.w: self.w.close()
        if self.e: done(self.e)
        self.task.cancel()

def on_udp(s):
    try:
        for _ in range(64):
            d, anc, _, src = s.recvmsg(65536, 64)
            dst = next((v for l, t, v in anc if l == socket.IPPROTO_IP and t == IP_RECVORIGDSTADDR), None)
            if not dst: continue
            dst = socket.inet_ntoa(dst[4:8]), struct.unpack("!H", dst[2:4])[0]
            if not public(dst[0]): continue
            u = Udp.all.get(src)
            if not u: u = Udp.all[src] = Udp(src)
            u.send(dst, d)
    except BlockingIOError: pass

async def housekeeping():
    while True:
        await asyncio.sleep(2)
        try:
            release([p for p in captured if not populated(p)])
            for p in [p for p in older if p not in captured]: del older[p]
            if any(older.values()):
                there = sockets("udp").keys() | sockets("udp6").keys()
                if any(v - there for v in older.values()):
                    for p in older: older[p] &= there
                    apply()
            if Udp.all:  # the game closed its socket
                there = sockets("udp")
                for u in [u for k, u in Udp.all.items() if k[1] not in there]: u.close()
        except (OSError, RuntimeError) as e: log("housekeeping:", e)

def noping_ready():
    try: ask_broker().close(); return True
    except OSError: return False

async def on_control(r, w):
    try:
        q = json.loads(await r.readline()); c = q.get("cmd"); a = {"result": "ok"}
        if c == "capture": a["result"] = capture(q["cgroup"])
        elif c == "off":
            release(list(captured))
            if state_off: open(state_off, "w").close()
        elif c == "on":
            if state_off and os.path.exists(state_off): os.unlink(state_off)
        elif c == "status":
            late, want = await loop.run_in_executor(None, too_late)
            a.update(noping=await loop.run_in_executor(None, noping_ready), off=off(), late=late, connected=want,
                     games=list(captured), recent=list(recent))
        else: a["result"] = "unknown command"
        w.write(json.dumps(a).encode() + b"\n"); await w.drain()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as e: log("control:", e)
    finally: w.close()

async def main():
    global loop
    loop = asyncio.get_running_loop()
    prepare()
    tcp = await asyncio.start_server(on_tcp, "127.0.0.1", TCP_PORT, limit=CHUNK, backlog=256)
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.setblocking(False)
    u.setsockopt(socket.IPPROTO_IP, IP_TRANSPARENT, 1); u.setsockopt(socket.IPPROTO_IP, IP_RECVORIGDSTADDR, 1)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    u.bind(("127.0.0.1", UDP_PORT)); loop.add_reader(u, on_udp, u)
    if os.path.exists(opt.control): os.unlink(opt.control)
    old = os.umask(0o177); ctl = await asyncio.start_unix_server(on_control, opt.control); os.umask(old)
    stop = asyncio.Event()
    for s in (signal.SIGTERM, signal.SIGINT): loop.add_signal_handler(s, stop.set)
    keep = loop.create_task(housekeeping()), loop.create_task(watch())
    log("ready")
    await stop.wait()
    captured.clear(); cleanup(); log("stopped")
    os._exit(0)

p = argparse.ArgumentParser()
p.add_argument("--broker", default=os.path.expanduser("~/.local/share/noping-linux/run/broker.sock")); p.add_argument("--control"); p.add_argument("--state"); p.add_argument("--uid", type=int, default=os.getuid()); p.add_argument("--cleanup", action="store_true")
p.add_argument("--appid", default=r"\d+", help="only this Steam game (for tests)")
opt = p.parse_args()
if opt.cleanup: cleanup(); sys.exit()
if opt.state: state_off = opt.state + "/off"
asyncio.run(main())
