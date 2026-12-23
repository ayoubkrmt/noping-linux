/* Stands in for NoPing: passes traffic through the callbacks; TCP to port 7001 is redirected to 7002. */
#include <winsock2.h>
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
typedef uint64_t ID;
static int (*tcpSend_)(ID, const char *, int), (*tcpRecv_)(ID, const char *, int);
static int (*udpSend_)(ID, const void *, const char *, int, void *), (*udpRecv_)(ID, const void *, const char *, int, void *);
static void nop(void *h) { (void)h; }
static void conn(void *h, ID i, unsigned char *info) {
    (void)h; (void)i; unsigned short *port = (void *)(info + 11 + 28 + 2);
    if (*port == htons(7001)) *port = htons(7002);
    if (*port == htons(7003)) *(unsigned long *)info = 0; /* leave alone */
}
static void ts(void *h, ID i, const char *b, int n) { (void)h; tcpSend_(i, b, n); }
static void tr(void *h, ID i, const char *b, int n) { (void)h; tcpRecv_(i, b, n); }
static void us(void *h, ID i, const void *a, const char *b, int n, void *o) { (void)h; udpSend_(i, a, b, n, o); }
static void ur(void *h, ID i, const void *a, const char *b, int n, void *o) { (void)h; udpRecv_(i, a, b, n, o); }
int main(void) {
    static void *v[16]; static struct { void **v; } h = { v };
    for (int i = 0; i < 16; i++) v[i] = (void *)nop;
    v[2] = (void *)conn; v[5] = (void *)tr; v[6] = (void *)ts; v[12] = (void *)ur; v[13] = (void *)us;
    HMODULE m = LoadLibraryA("nfapi.dll");
#define G(n) (void *)GetProcAddress(m, n)
    int (*init)(const char *, void *) = G("?nf_init@nfapi@@YA?AW4_NF_STATUS@@PEBDPEAVNF_EventHandler@1@@Z");
    tcpSend_ = G("?nf_tcpPostSend@nfapi@@YA?AW4_NF_STATUS@@_KPEBDH@Z");
    tcpRecv_ = G("?nf_tcpPostReceive@nfapi@@YA?AW4_NF_STATUS@@_KPEBDH@Z");
    udpSend_ = G("?nf_udpPostSend@nfapi@@YA?AW4_NF_STATUS@@_KPEBEPEBDHPEFAU_NF_UDP_OPTIONS@1@@Z");
    udpRecv_ = G("?nf_udpPostReceive@nfapi@@YA?AW4_NF_STATUS@@_KPEBEPEBDHPEFAU_NF_UDP_OPTIONS@1@@Z");
    printf("fake: dll=%p init=%d\n", (void *)m, init ? init("npfilter", &h) : -99); fflush(stdout);
    Sleep(25000); return 0;
}
