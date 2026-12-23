"""The internet side: 203.0.113.5 (and private 192.168.50.1). First line/prefix sent back is who we see."""
import socket, socketserver, threading
class T(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(self.client_address[0].ljust(15).encode())
        while d := self.request.recv(262144): self.request.sendall(d)
class S(socketserver.ThreadingTCPServer): allow_reuse_address = True; daemon_threads = True; request_queue_size = 128
class Bye(socketserver.BaseRequestHandler):
    def handle(self): self.request.sendall(b"bye")
threading.Thread(target=S(("0.0.0.0", 7001), T).serve_forever, daemon=True).start()
threading.Thread(target=S(("0.0.0.0", 7002), Bye).serve_forever, daemon=True).start()
def udp(ip, port):
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20); u.bind((ip, port))
    while True: d, a = u.recvfrom(65536); u.sendto(a[0].ljust(15).encode() + d, a)
for a in (("203.0.113.5", 7010), ("203.0.113.6", 7011)): threading.Thread(target=udp, args=a, daemon=True).start()
print("up", flush=True); threading.Event().wait()
