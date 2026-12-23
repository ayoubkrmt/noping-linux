/* Traffic. The relay connects to 127.0.0.1:47800, one TCP connection per game socket, and sends one line:
 *
 *   tcp <game.exe> <ip> <port>\n   answered "ok <ip> <port>\n" (where it really goes), then raw data
 *   udp <game.exe>\n               answered "ok\n", then frames both ways: u16 length, ip[4], port (all
 *                                  big-endian, length counts the data only), data
 *   games\n                        answered "ok <game.exe>|<game.exe>\n": what NoPing is connected for now
 *
 * A space in the name is written %20. NoPing sees a socket owned by a process with the game's name (idle.exe, copied to that name).
 */
typedef uint64_t ENDPOINT_ID;
#pragma pack(push, 1)
typedef struct { unsigned long filteringFlag, processId; unsigned char direction; unsigned short ip_family;
                 unsigned char localAddress[28], remoteAddress[28]; } NF_TCP_CONN_INFO;
typedef struct { unsigned long processId; unsigned short ip_family; unsigned char localAddress[28]; } NF_UDP_CONN_INFO;
typedef struct { unsigned long flags; long optionsLength; unsigned char options[1]; } NF_UDP_OPTIONS;
#pragma pack(pop)
_Static_assert(sizeof(NF_TCP_CONN_INFO) == 67, "NF_TCP_CONN_INFO");
enum { EV_tcpConnectRequest = 2, EV_tcpConnected, EV_tcpClosed, EV_tcpReceive, EV_tcpSend, EV_udpCreated = 9,
       EV_udpConnectRequest, EV_udpClosed, EV_udpReceive, EV_udpSend };
enum { F_BLOCK = 1, F_FILTER = 2 };

typedef struct Flow {
    struct Flow *next;
    ENDPOINT_ID id;
    int udp, filter, refs, dead;
    SOCKET game, net;       /* towards the relay; towards the internet or NoPing's local proxy */
    CRITICAL_SECTION wr;    /* one writer at a time towards the relay */
    NF_TCP_CONN_INFO tcp;
    NF_UDP_CONN_INFO info;
    unsigned long posts;
} Flow;

static CRITICAL_SECTION flows_lock, events; /* events: one callback at a time, like the driver's thread */
static Flow *flows;
static ENDPOINT_ID next_id = 1;
static SOCKET listener = INVALID_SOCKET;
static char games[4096]; /* program names in NoPing's rules, separated by |; under flows_lock */

static Flow *get(ENDPOINT_ID id)
{
    EnterCriticalSection(&flows_lock);
    Flow *f = flows;
    while (f && f->id != id) f = f->next;
    if (f) f->refs++;
    LeaveCriticalSection(&flows_lock);
    return f;
}
static void put(Flow *f)
{
    EnterCriticalSection(&flows_lock);
    int last = --f->refs == 0;
    if (last) for (Flow **p = &flows; *p; p = &(*p)->next) if (*p == f) { *p = f->next; break; }
    LeaveCriticalSection(&flows_lock);
    if (!last) return;
    if (f->net != INVALID_SOCKET) closesocket(f->net);
    closesocket(f->game);
    DeleteCriticalSection(&f->wr);
    free(f);
}
static int send_all(SOCKET s, const char *b, int n)
{
    while (n > 0) { int k = send(s, b, n, 0); if (k <= 0) return 0; b += k; n -= k; }
    return 1;
}
static int recv_all(SOCKET s, char *b, int n)
{
    while (n > 0) { int k = recv(s, b, n, 0); if (k <= 0) return 0; b += k; n -= k; }
    return 1;
}
static const char *sa(const void *p, char *b)
{
    const struct sockaddr_in *a = p;
    if (!a || a->sin_family != AF_INET) return "?";
    const unsigned char *i = (const unsigned char *)&a->sin_addr;
    sprintf(b, "%u.%u.%u.%u:%u", i[0], i[1], i[2], i[3], ntohs(a->sin_port));
    return b;
}
static int udp_to_game(Flow *f, const struct sockaddr_in *from, const char *buf, int len)
{
    char h[8] = { (char)(len >> 8), (char)len };
    if (!from || from->sin_family != AF_INET || len < 0 || len > 65507) return 0;
    memcpy(h + 2, &from->sin_addr, 4);
    memcpy(h + 6, &from->sin_port, 2);
    EnterCriticalSection(&f->wr);
    int ok = send_all(f->game, h, 8) && send_all(f->game, buf, len);
    LeaveCriticalSection(&f->wr);
    return ok;
}

/* one idle process per game name */
static DWORD standin(const char *exe)
{
    static struct { char name[64]; HANDLE h; DWORD pid; } s[16];
    static HANDLE job;
    DWORD pid = 0;
    if (strlen(exe) >= 64 || strpbrk(exe, "\\/:*?\"<>|")) return 0;
    EnterCriticalSection(&flows_lock);
    for (int i = 0; i < 16; i++) {
        if (s[i].h && !_stricmp(s[i].name, exe)) { pid = s[i].pid; break; }
        if (s[i].h) continue;
        char path[MAX_PATH];
        STARTUPINFOA si = { .cb = sizeof si };
        PROCESS_INFORMATION pi;
        CreateDirectoryA("C:\\NoPingShim\\games", NULL);
        snprintf(path, sizeof path, "C:\\NoPingShim\\games\\%s", exe);
        CopyFileA("Z:\\shim-dlls\\idle.exe", path, FALSE);
        if (!job) { /* the stand-ins end with NoPing */
            JOBOBJECT_EXTENDED_LIMIT_INFORMATION l = { .BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE };
            job = CreateJobObjectW(NULL, NULL);
            SetInformationJobObject(job, JobObjectExtendedLimitInformation, &l, sizeof l);
        }
        if (!CreateProcessA(path, NULL, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
            say("stand-in %s: error %lu", exe, GetLastError());
            break;
        }
        AssignProcessToJobObject(job, pi.hProcess);
        CloseHandle(pi.hThread);
        strcpy(s[i].name, exe);
        s[i].h = pi.hProcess;
        pid = s[i].pid = pi.dwProcessId;
        say("stand-in %s is pid %lu", exe, pid);
        break;
    }
    LeaveCriticalSection(&flows_lock);
    return pid;
}

#define CALL(slot, type, ...) do { EnterCriticalSection(&events); if (handler) ((type)handler->vtbl[slot])(handler, __VA_ARGS__); \
    LeaveCriticalSection(&events); } while (0)
typedef void (*ev_tcp)(Handler *, ENDPOINT_ID, NF_TCP_CONN_INFO *);
typedef void (*ev_tdata)(Handler *, ENDPOINT_ID, const char *, int);
typedef void (*ev_udp)(Handler *, ENDPOINT_ID, NF_UDP_CONN_INFO *);
typedef void (*ev_udata)(Handler *, ENDPOINT_ID, const unsigned char *, const char *, int, NF_UDP_OPTIONS *);

/* internet side -> NoPing, or straight to the game when NoPing does not filter this socket */
static DWORD WINAPI from_net(void *arg)
{
    Flow *f = arg;
    char *b = malloc(65536);
    for (;;) {
        if (f->udp) {
            struct sockaddr_in a;
            int al = sizeof a, n = recvfrom(f->net, b, 65536, 0, (void *)&a, &al);
            if (f->dead) break;
            if (n < 0) { if (WSAGetLastError() == WSAECONNRESET) continue; break; }
            NF_UDP_OPTIONS o = { 0 };
            if (f->filter) CALL(EV_udpReceive, ev_udata, f->id, (unsigned char *)&a, b, n, &o);
            else udp_to_game(f, &a, b, n);
        } else {
            int n = recv(f->net, b, 65536, 0);
            if (n > 0 && !f->filter) { if (!send_all(f->game, b, n)) break; continue; }
            if (f->filter) CALL(EV_tcpReceive, ev_tdata, f->id, b, n > 0 ? n : 0);
            if (n <= 0) break;
        }
    }
    free(b);
    if (!f->udp) shutdown(f->game, SD_BOTH);
    put(f);
    return 0;
}

static DWORD WINAPI client(void *arg)
{
    SOCKET c = (SOCKET)arg;
    char line[256], exe[64] = "", ip[32] = "", reply[64], x[32], y[32], *b;
    int n = 0, port = 0, on = 1;
    while (n < (int)sizeof line - 1 && recv(c, line + n, 1, 0) == 1 && line[n] != '\n') n++;
    line[n] = 0;
    if (!strcmp(line, "games")) {
        char all[sizeof games + 8];
        EnterCriticalSection(&flows_lock);
        sprintf(all, "ok %s\n", games);
        LeaveCriticalSection(&flows_lock);
        send_all(c, all, (int)strlen(all));
        closesocket(c);
        return 0;
    }
    int udp = !strncmp(line, "udp ", 4);
    DWORD pid = 0;
    int parsed = udp ? sscanf(line, "udp %63s", exe) == 1 : sscanf(line, "tcp %63s %31s %d", exe, ip, &port) == 3;
    for (char *p; (p = strstr(exe, "%20"));) { *p = ' '; memmove(p + 1, p + 3, strlen(p + 3) + 1); }
    if (!parsed || !(pid = standin(exe))) {
        send(c, "err\n", 4, 0);
        closesocket(c);
        return 0;
    }
    setsockopt(c, IPPROTO_TCP, TCP_NODELAY, (char *)&on, sizeof on);
    Flow *f = calloc(1, sizeof *f);
    f->udp = udp; f->filter = 1; f->refs = 1; f->game = c;
    InitializeCriticalSection(&f->wr);
    f->net = socket(AF_INET, udp ? SOCK_DGRAM : SOCK_STREAM, 0);
    struct sockaddr_in l = { .sin_family = AF_INET }, r = { .sin_family = AF_INET, .sin_port = htons((unsigned short)port) };
    int ll = sizeof l;
    bind(f->net, (void *)&l, sizeof l);
    getsockname(f->net, (void *)&l, &ll);
    EnterCriticalSection(&flows_lock);
    f->id = next_id++; f->next = flows; flows = f;
    LeaveCriticalSection(&flows_lock);
    b = malloc(65536);

    if (udp) {
        f->info.processId = pid;
        f->info.ip_family = AF_INET;
        memcpy(f->info.localAddress, &l, sizeof l);
        CALL(EV_udpCreated, ev_udp, f->id, &f->info);
        say("udp #%llu %s port %u, filter=%d", f->id, exe, ntohs(l.sin_port), f->filter);
        f->refs++;
        CloseHandle(CreateThread(NULL, 0, from_net, f, 0, NULL));
        send_all(c, "ok\n", 3);
        unsigned char h[8];
        while (recv_all(c, (char *)h, 8)) {
            int len = h[0] << 8 | h[1];
            if (!recv_all(c, b, len)) break;
            struct sockaddr_in to = { .sin_family = AF_INET };
            memcpy(&to.sin_addr, h + 2, 4);
            memcpy(&to.sin_port, h + 6, 2);
            NF_UDP_OPTIONS o = { 0 };
            if (f->filter) CALL(EV_udpSend, ev_udata, f->id, (unsigned char *)&to, b, len, &o);
            else sendto(f->net, b, len, 0, (void *)&to, sizeof to);
        }
        CALL(EV_udpClosed, ev_udp, f->id, &f->info);
    } else {
        inet_pton(AF_INET, ip, &r.sin_addr);
        f->tcp.filteringFlag = F_FILTER | 16; /* indicate connect requests */
        f->tcp.processId = pid;
        f->tcp.direction = 2; /* out */
        f->tcp.ip_family = AF_INET;
        memcpy(f->tcp.localAddress, &l, sizeof l);
        memcpy(f->tcp.remoteAddress, &r, sizeof r);
        CALL(EV_tcpConnectRequest, ev_tcp, f->id, &f->tcp);
        f->filter = f->filter && (f->tcp.filteringFlag & F_FILTER);
        memcpy(&r, f->tcp.remoteAddress, sizeof r);
        say("tcp #%llu %s %s -> %s:%d goes to %s, flags 0x%lx", f->id, exe, sa(&l, x), ip, port, sa(&r, y), f->tcp.filteringFlag);
        if ((f->tcp.filteringFlag & F_BLOCK) || connect(f->net, (void *)&r, sizeof r)) {
            say("tcp #%llu failed: %d", f->id, WSAGetLastError());
            send_all(c, "err\n", 4);
        } else {
            setsockopt(f->net, IPPROTO_TCP, TCP_NODELAY, (char *)&on, sizeof on);
            CALL(EV_tcpConnected, ev_tcp, f->id, &f->tcp);
            sprintf(reply, "ok %s\n", sa(&r, y));
            *strrchr(reply, ':') = ' ';
            send_all(c, reply, (int)strlen(reply));
            f->refs++;
            CloseHandle(CreateThread(NULL, 0, from_net, f, 0, NULL));
            while ((n = recv(c, b, 65536, 0)) > 0) {
                if (f->filter) CALL(EV_tcpSend, ev_tdata, f->id, b, n);
                else if (!send_all(f->net, b, n)) break;
            }
        }
        CALL(EV_tcpClosed, ev_tcp, f->id, &f->tcp);
    }
    say("%s #%llu closed", udp ? "udp" : "tcp", f->id);
    f->dead = 1;
    shutdown(f->net, SD_BOTH);
    if (udp) { closesocket(f->net); f->net = INVALID_SOCKET; }
    free(b);
    put(f);
    return 0;
}

static void serve(void)
{
    WSADATA w;
    WSAStartup(MAKEWORD(2, 2), &w);
    listener = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(47800) };
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(listener, (void *)&a, sizeof a) || listen(listener, 64)) { say("cannot listen on 47800: %d", WSAGetLastError()); WaitForSingleObject(stop, INFINITE); return; }
    say("ready for traffic on 127.0.0.1:47800");
    for (SOCKET c; (c = accept(listener, NULL, NULL)) != INVALID_SOCKET;) CloseHandle(CreateThread(NULL, 0, client, (void *)c, 0, NULL));
    WaitForSingleObject(stop, INFINITE);
}

/* ---- calls from NoPing ---- */
#define NOTE(f, what, to) do { char x_[32]; if ((f)->posts++ < 4) say("%s(#%llu, %d bytes%s%s)", what, id, len, (to) ? " " : "", (to) ? sa(to, x_) : ""); } while (0)
NF_STATUS shim_nf_tcpPostSend(ENDPOINT_ID id, const char *buf, int len)
{
    Flow *f = get(id); if (!f) return -2;
    NOTE(f, "nf_tcpPostSend", (void *)0);
    int ok = len ? send_all(f->net, buf, len) : !shutdown(f->net, SD_SEND);
    put(f); return ok ? 0 : -1;
}
NF_STATUS shim_nf_tcpPostReceive(ENDPOINT_ID id, const char *buf, int len)
{
    Flow *f = get(id); if (!f) return -2;
    NOTE(f, "nf_tcpPostReceive", (void *)0);
    int ok = len ? send_all(f->game, buf, len) : !shutdown(f->game, SD_SEND);
    put(f); return ok ? 0 : -1;
}
NF_STATUS shim_nf_udpPostSend(ENDPOINT_ID id, const unsigned char *to, const char *buf, int len, NF_UDP_OPTIONS *o)
{
    (void)o; Flow *f = get(id); if (!f) return -2;
    NOTE(f, "nf_udpPostSend", to);
    int n = sendto(f->net, buf, len, 0, (const void *)to, sizeof(struct sockaddr_in));
    put(f); return n == len ? 0 : -1;
}
NF_STATUS shim_nf_udpPostReceive(ENDPOINT_ID id, const unsigned char *from, const char *buf, int len, NF_UDP_OPTIONS *o)
{
    (void)o; Flow *f = get(id); if (!f) return -2;
    NOTE(f, "nf_udpPostReceive", from);
    int ok = udp_to_game(f, (const void *)from, buf, len);
    put(f); return ok ? 0 : -1;
}
static NF_STATUS unfilter(ENDPOINT_ID id, const char *what)
{
    Flow *f = get(id); say("%s(#%llu)", what, id); if (!f) return -2;
    f->filter = 0; put(f); return 0;
}
NF_STATUS shim_nf_tcpDisableFiltering(ENDPOINT_ID id) { return unfilter(id, "nf_tcpDisableFiltering"); }
NF_STATUS shim_nf_udpDisableFiltering(ENDPOINT_ID id) { return unfilter(id, "nf_udpDisableFiltering"); }
NF_STATUS shim_nf_getUDPConnInfo(ENDPOINT_ID id, NF_UDP_CONN_INFO *out)
{
    Flow *f = get(id); if (!f || !out) return -2;
    *out = f->info; put(f); return 0;
}
