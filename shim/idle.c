/* The process NoPing sees as "the game": does nothing. */
#include <windows.h>
int WINAPI WinMain(HINSTANCE a, HINSTANCE b, LPSTR c, int d) { (void)a; (void)b; (void)c; (void)d; Sleep(INFINITE); return 0; }
