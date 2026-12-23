"""The noping-game command's talk with the relay."""
import glob, json, os, socket, sys
SOCK = os.environ.get("NOPING_CONTROL", "/run/noping-helper/control.sock")
def ask(**q):
    s = socket.socket(socket.AF_UNIX); s.settimeout(10)
    try: s.connect(SOCK)
    except OSError: sys.exit("noping-game: the helper is not running, so games use the normal internet")
    try: s.sendall(json.dumps(q).encode() + b"\n"); return json.loads(s.makefile().readline())
    except (OSError, ValueError): sys.exit("noping-game: the helper gave no answer (journalctl -u 'noping-helper@*')")
def capture(path):
    r = ask(cmd="capture", cgroup=path)["result"]
    print("noping-game:", "this game's new connections go to NoPing" if r == "ok" else f"normal internet: {r}")
    return r == "ok"
c = sys.argv[1]
if c == "capture": sys.exit(not capture(sys.argv[2]))
if c == "attach":
    u = os.getuid(); d = f"/sys/fs/cgroup/user.slice/user-{u}.slice/user@{u}.service/app.slice/"
    found = glob.glob(d + "app-steam-app*.scope") + glob.glob(d + "noping-game-*.scope")
    if not found: sys.exit("noping-game: no running Steam game found")
    sys.exit(not all([capture(p.removeprefix("/sys/fs/cgroup")) for p in found]))
if c in ("on", "off"): print("noping-game: switched", c, "-", ask(cmd=c)["result"]); sys.exit()
r = ask(cmd="status"); size = lambda n: f"{n/1024:.0f} KB" if n < 1 << 20 else f"{n/(1<<20):.1f} MB"
print("NoPing running:", "yes" if r["noping"] else "no"); print("Capture:", "OFF" if r["off"] else "on")
print("Connected in NoPing for:", ", ".join(r["connected"]) or "nothing")
print("Games captured:", len(r["games"]))
for x in r["late"]: print(f"  {x} was started before NoPing was connected: restart it, or run noping-game attach")
for e in r["recent"][-15:]:
    print(f"  {e['time']} {'open  ' if e['open'] else 'closed'} {e['proto']} {e['exe']} {e['to']}  sent {size(e['up'])}, received {size(e['down'])}  -> {e['via']}")
