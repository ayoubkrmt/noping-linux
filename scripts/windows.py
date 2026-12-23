#!/usr/bin/env python3
"""Print X11 windows whose title contains the given text (default: NoPing): id, size, mapped, title."""
import ctypes as C, sys
want = (sys.argv[1] if len(sys.argv) > 1 else "noping").lower()
x = C.CDLL("libX11.so.6"); W = C.c_ulong
x.XOpenDisplay.restype = C.c_void_p; x.XDefaultRootWindow.restype = W; x.XDefaultRootWindow.argtypes = [C.c_void_p]
x.XQueryTree.argtypes = [C.c_void_p, W, C.POINTER(W), C.POINTER(W), C.POINTER(C.POINTER(W)), C.POINTER(C.c_uint)]
x.XFetchName.argtypes = [C.c_void_p, W, C.POINTER(C.c_char_p)]; x.XFree.argtypes = [C.c_void_p]
class A(C.Structure):
    _fields_ = [("x", C.c_int), ("y", C.c_int), ("w", C.c_int), ("h", C.c_int), ("pad", C.c_char * 200)]
x.XGetWindowAttributes.argtypes = [C.c_void_p, W, C.POINTER(A)]
H = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p); h = H(lambda d, e: 0); x.XSetErrorHandler(h)
d = x.XOpenDisplay(None)
def walk(w, depth=0):
    n = C.c_char_p()
    if x.XFetchName(d, w, C.byref(n)) and n.value and want in n.value.decode("utf-8", "replace").lower():
        a = A(); x.XGetWindowAttributes(d, w, C.byref(a)); print(hex(w), f"{a.w}x{a.h}+{a.x}+{a.y}", n.value.decode("utf-8", "replace"))
    r, p, k, c = W(), W(), C.POINTER(W)(), C.c_uint()
    if depth < 4 and x.XQueryTree(d, w, C.byref(r), C.byref(p), C.byref(k), C.byref(c)):
        for i in range(c.value): walk(k[i], depth + 1)
        if c.value: x.XFree(k)
walk(x.XDefaultRootWindow(d))
