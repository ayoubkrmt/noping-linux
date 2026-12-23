// A Windows "game" for the tests: opens TCP the three ways games do, and UDP from one socket.
// usage: winclient.exe WEB_IP HOST ECHO_IP [RESULT_FILE]   prints the public address each way is seen from
#include <winsock2.h>
#include <mswsock.h>
#include <ws2tcpip.h>
#include <stdio.h>
#include <string.h>
static struct sockaddr_in at(const char *ip, int port) { struct sockaddr_in a = {0}; a.sin_family = AF_INET; a.sin_port = htons(port); inet_pton(AF_INET, ip, &a.sin_addr); return a; }
static void web(SOCKET s, const char *host, const char *how) {
  char q[256], b[4096]; int n = 0, r; u_long off = 0; ioctlsocket(s, FIONBIO, &off);
  DWORD t = 8000; setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (char *)&t, sizeof t);
  sprintf(q, "GET / HTTP/1.1\r\nHost: %s\r\nUser-Agent: curl/8\r\nConnection: close\r\n\r\n", host); send(s, q, (int)strlen(q), 0);
  while (n < 4000 && (r = recv(s, b + n, 4000 - n, 0)) > 0) n += r;
  b[n] = 0; char *p = strstr(b, "\r\n\r\n"); printf("%s %s\n", how, p ? p + 4 : "no answer"); fflush(stdout); closesocket(s);
}
// late IP PORT WANT: opens a connection and leaves it alone for a second, as Path of Exile 2 does. Until the
// game touches it, only wineserver holds the socket.
static int late(char **v) {
  struct sockaddr_in a = at(v[2], atoi(v[3])); SOCKET s = WSASocketW(AF_INET, SOCK_STREAM, 0, 0, 0, WSA_FLAG_OVERLAPPED);
  HANDLE e = CreateEventW(0, 0, 0, 0); WSAEventSelect(s, e, FD_CONNECT | FD_READ | FD_CLOSE); connect(s, (void *)&a, sizeof a);
  WaitForSingleObject(e, 8000); Sleep(1000); char b[16] = {0}; int n = 0, r;
  for (int i = 0; n < 15 && i < 50; i++) { if ((r = recv(s, b + n, 15 - n, 0)) > 0) n += r; else Sleep(100); }
  for (n = 0; b[n] > ' '; n++); b[n] = 0; int ok = !strcmp(b, v[4]);
  printf("%s windows program, connection left alone at first, seen from %s\n", ok ? "   ok  " : "   FAIL", b); fflush(stdout); return !ok;
}
int main(int c, char **v) {
  if (c > 4 && strcmp(v[1], "late")) freopen(v[4], "w", stdout);
  WSADATA w; WSAStartup(MAKEWORD(2, 2), &w); if (!strcmp(v[1], "late")) return late(v);
  struct sockaddr_in a = at(v[1], 80), any = at("0.0.0.0", 0); DWORD t0 = GetTickCount();
  SOCKET s = socket(AF_INET, SOCK_STREAM, 0); connect(s, (void *)&a, sizeof a); web(s, v[2], "tcp-blocking");
  s = socket(AF_INET, SOCK_STREAM, 0); u_long on = 1; ioctlsocket(s, FIONBIO, &on); connect(s, (void *)&a, sizeof a);
  fd_set f; FD_ZERO(&f); FD_SET(s, &f); struct timeval tv = {8, 0}; select(0, 0, &f, 0, &tv); web(s, v[2], "tcp-nonblocking");
  s = WSASocketW(AF_INET, SOCK_STREAM, 0, 0, 0, WSA_FLAG_OVERLAPPED); bind(s, (void *)&any, sizeof any);
  GUID g = WSAID_CONNECTEX; LPFN_CONNECTEX cx = 0; DWORD n; WSAIoctl(s, SIO_GET_EXTENSION_FUNCTION_POINTER, &g, sizeof g, &cx, sizeof cx, &n, 0, 0);
  OVERLAPPED o = {0}; o.hEvent = CreateEventW(0, 1, 0, 0); if (!cx(s, (void *)&a, sizeof a, 0, 0, 0, &o) && WSAGetLastError() == ERROR_IO_PENDING) WaitForSingleObject(o.hEvent, 8000);
  setsockopt(s, SOL_SOCKET, SO_UPDATE_CONNECT_CONTEXT, 0, 0); web(s, v[2], "tcp-connectex");
  SOCKET u = socket(AF_INET, SOCK_DGRAM, 0); DWORD t = 2000; setsockopt(u, SOL_SOCKET, SO_RCVTIMEO, (char *)&t, sizeof t);
  struct sockaddr_in e = at(v[3], 19302), from; int ok = 0; unsigned ip = 0;
  for (int i = 0; i < 20; i++) {
    unsigned char q[20] = {0, 1, 0, 0, 0x21, 0x12, 0xA4, 0x42, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, (unsigned char)i}, b[1500]; int l = sizeof from;
    sendto(u, (char *)q, 20, 0, (void *)&e, sizeof e); int r = recvfrom(u, (char *)b, sizeof b, 0, (void *)&from, &l);
    if (r >= 32 && from.sin_addr.s_addr == e.sin_addr.s_addr) for (int k = 20; k + 12 <= r;) { int ty = b[k] << 8 | b[k + 1], le = b[k + 2] << 8 | b[k + 3];
      if (ty == 0x20) { ip = (b[k + 8] << 24 | b[k + 9] << 16 | b[k + 10] << 8 | b[k + 11]) ^ 0x2112A442; ok++; } k += 4 + ((le + 3) & ~3); }
  }
  printf("udp %u.%u.%u.%u (%d/20 answers)\ndone in %lu ms\n", ip >> 24, ip >> 16 & 255, ip >> 8 & 255, ip & 255, ok, GetTickCount() - t0); fflush(stdout);
  return 0;
}
