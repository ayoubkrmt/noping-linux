import os, re, socket, struct, sys, time
def web():
    s = socket.create_connection(("api.ipify.org", 80), 8); s.settimeout(8)
    s.sendall(b"GET / HTTP/1.1\r\nHost: api.ipify.org\r\nUser-Agent: curl/8\r\nConnection: close\r\n\r\n")
    return re.search(rb"\r\n\r\n(?:.*\r\n)?(\d+\.\d+\.\d+\.\d+)", s.makefile("rb").read())[1].decode()
def stun():
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.settimeout(2); a = (socket.gethostbyname("stun.l.google.com"), 19302); ok = 0; ip = None
    for _ in range(20):
        u.sendto(struct.pack("!HHI", 1, 0, 0x2112A442) + os.urandom(12), a)
        try: d, frm = u.recvfrom(2048)
        except OSError: continue
        i = d.find(b"\x00\x20\x00\x08", 20); ip = socket.inet_ntoa(struct.pack("!I", struct.unpack("!I", d[i+8:i+12])[0] ^ 0x2112A442)); ok += frm == a
    return ip, ok
if sys.argv[1] == "print": print(web()); sys.exit()
if sys.argv[1] == "wait": sys.stdin.readline()   # until this group is captured
home = sys.argv[2]; w, (s, n) = web(), stun(); show = lambda x: "HOME ADDRESS" if x == home else x
print(f"  {sys.argv[3]}: TCP seen as {show(w)}; UDP seen as {show(s)}, {n}/20 answers")
