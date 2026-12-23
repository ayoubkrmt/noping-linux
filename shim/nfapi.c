/* nfapi.dll stand-in for NoPing under Wine.
 *
 * NoPingBackend.exe drives its capture driver (npfilter.sys, NetFilter SDK) through nfapi.dll. Wine
 * cannot load that driver, so this DLL answers in its place and reports the connections a relay on
 * the Linux side brings to it (traffic.inc). Struct layouts and the vtable order come from the NetFilter SDK as documented in
 * github.com/femoral/exitlag-linux and github.com/murdoockds/exitlag-relay (both MIT).
 *
 * Log: C:\NoPingShim\shim.log
 */
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int NF_STATUS;
typedef struct { void **vtbl; } Handler;

#pragma pack(push, 1)
typedef struct {
    int protocol;
    unsigned long processId;
    unsigned char direction;
    unsigned short localPort, remotePort, ip_family;
    unsigned char localIp[16], localMask[16], remoteIp[16], remoteMask[16];
    unsigned long filteringFlag;
    wchar_t processName[MAX_PATH];
    unsigned char redirectTo[28];
    unsigned long localProxyProcessId;
    unsigned short localPortRange[2], remotePortRange[2];
} NF_RULE_EX;
#pragma pack(pop)
_Static_assert(sizeof(NF_RULE_EX) == 0x283, "NF_RULE_EX");

static CRITICAL_SECTION lock;
static FILE *out;
static Handler *handler;
static HANDLE stop, worker;

static void say(const char *fmt, ...)
{
    if (!out) return;
    SYSTEMTIME t;
    GetLocalTime(&t);
    EnterCriticalSection(&lock);
    fprintf(out, "%02d:%02d:%02d.%03d ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    va_list ap;
    va_start(ap, fmt);
    vfprintf(out, fmt, ap);
    va_end(ap);
    fputc('\n', out);
    fflush(out);
    LeaveCriticalSection(&lock);
}

#include "traffic.inc"

static DWORD WINAPI run(void *arg)
{
    (void)arg;
    ((void (*)(Handler *))handler->vtbl[0])(handler); /* threadStart */
    serve();
    ((void (*)(Handler *))handler->vtbl[1])(handler); /* threadEnd */
    return 0;
}

NF_STATUS shim_nf_init(const char *driver, Handler *h)
{
    say("nf_init(%s, %p)", driver ? driver : "(null)", (void *)h);
    if (!h) return -1;
    if (worker) return 0;
    handler = h;
    stop = CreateEventW(NULL, TRUE, FALSE, NULL);
    worker = CreateThread(NULL, 0, run, NULL, 0, NULL);
    return worker ? 0 : -1;
}

void shim_nf_free(void)
{
    say("nf_free()");
    if (!worker) return;
    SetEvent(stop);
    if (listener != INVALID_SOCKET) { closesocket(listener); listener = INVALID_SOCKET; }
    WaitForSingleObject(worker, 5000);
    CloseHandle(worker);
    CloseHandle(stop);
    worker = stop = NULL;
    handler = NULL;
    *games = 0;
}

static void ip4(const unsigned char *p, char *b) { sprintf(b, "%u.%u.%u.%u", p[0], p[1], p[2], p[3]); }

static void rule(int i, const NF_RULE_EX *r)
{
    char name[MAX_PATH * 3], lip[20], lm[20], rip[20], rm[20], to[20];
    WideCharToMultiByte(CP_UTF8, 0, r->processName, -1, name, sizeof name, NULL, NULL);
    ip4(r->localIp, lip); ip4(r->localMask, lm); ip4(r->remoteIp, rip); ip4(r->remoteMask, rm);
    ip4(r->redirectTo + 4, to);
    say("  #%d proto=%d pid=%lu dir=%u fam=%u lport=%u(%u-%u) rport=%u(%u-%u) local=%s/%s remote=%s/%s "
        "flag=0x%lx redirect=%s:%u proxypid=%lu name='%s'", i, r->protocol, r->processId, r->direction,
        r->ip_family, ntohs(r->localPort), ntohs(r->localPortRange[0]), ntohs(r->localPortRange[1]),
        ntohs(r->remotePort), ntohs(r->remotePortRange[0]), ntohs(r->remotePortRange[1]), lip, lm, rip, rm,
        r->filteringFlag, to, ntohs(*(unsigned short *)(r->redirectTo + 2)), r->localProxyProcessId, name);
    char *b = strrchr(name, '\\'), list[sizeof games + 2], one[MAX_PATH * 3 + 2];
    b = b ? b + 1 : name;
    b += strspn(b, "*");
    if (!*b || !r->filteringFlag) return;
    sprintf(list, "|%s|", games);
    sprintf(one, "|%s|", b);
    if (!strstr(list, one) && strlen(games) + strlen(one) < sizeof games) { if (*games) strcat(games, "|"); strcat(games, b); }
}

NF_STATUS shim_nf_setRulesEx(const NF_RULE_EX *r, int n)
{
    say("nf_setRulesEx(%d)", n);
    EnterCriticalSection(&flows_lock);
    *games = 0;
    for (int i = 0; r && i < n && i < 200; i++) rule(i, &r[i]);
    LeaveCriticalSection(&flows_lock);
    return 0;
}

void shim_nf_setOptions(DWORD threads, DWORD flags) { say("nf_setOptions(threads=%lu, flags=0x%lx)", threads, flags); }
void shim_nf_adjustProcessPriviledges(void) { say("nf_adjustProcessPriviledges()"); }

/* Everything else: note the call and report success. */
#define STUB(name) uint64_t stub_##name(uint64_t a, uint64_t b) { say(#name "(0x%llx, 0x%llx) [stub]", a, b); return 0; }
#include "stubs.inc"

BOOL WINAPI DllMain(HINSTANCE self, DWORD why, void *reserved)
{
    (void)reserved;
    if (why == DLL_PROCESS_ATTACH) {
        char exe[MAX_PATH] = "";
        DisableThreadLibraryCalls(self);
        InitializeCriticalSection(&lock);
        InitializeCriticalSection(&flows_lock);
        InitializeCriticalSection(&events);
        CreateDirectoryA("C:\\NoPingShim", NULL);
        out = fopen("C:\\NoPingShim\\shim.log", "a");
        GetModuleFileNameA(NULL, exe, sizeof exe);
        say("---- loaded into %s", exe);
    }
    return TRUE;
}
