#!/usr/bin/env python3
"""Let the browser's sign-in answer (http://127.0.0.1:PORT/callback) reach the app in its private network.

  callback.py inner SOCKET        inside the network: SOCKET -> 127.0.0.1:<port named by the outer half>
  callback.py outer SOCKET URL    outside: if URL's redirect_uri is http://127.0.0.1:PORT, listen on
                                  that port, on localhost only, for five minutes
"""
import asyncio, os, sys, urllib.parse as up

async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data); await w.drain()
        if w.can_write_eof(): w.write_eof()
    except OSError:
        pass

async def join(r1, w1, r2, w2):
    await asyncio.gather(pipe(r1, w2), pipe(r2, w1))
    for w in (w1, w2): w.close()

async def inner(sock):
    async def on(r, w):
        try:
            port = int(await r.readline())
            r2, w2 = await asyncio.open_connection("127.0.0.1", port)
        except (OSError, ValueError):
            return w.close()
        await join(r, w, r2, w2)
    if os.path.exists(sock): os.unlink(sock)
    server = await asyncio.start_unix_server(on, sock)
    os.chmod(sock, 0o600)
    await server.serve_forever()

async def outer(sock, url):
    uri = up.parse_qs(up.urlsplit(url).query).get("redirect_uri", [""])[0]
    back = up.urlsplit(uri)
    if back.scheme != "http" or back.hostname not in ("127.0.0.1", "localhost") or (back.port or 0) < 1024:
        return
    async def on(r, w):
        try:
            r2, w2 = await asyncio.open_unix_connection(sock)
        except OSError:
            return w.close()
        w2.write(b"%d\n" % back.port)
        await join(r, w, r2, w2)
    await asyncio.start_server(on, "127.0.0.1", back.port)
    print(f"sign-in answer: relaying 127.0.0.1:{back.port} for 5 minutes", file=sys.stderr, flush=True)
    await asyncio.sleep(300)

asyncio.run(inner(sys.argv[2]) if sys.argv[1] == "inner" else outer(*sys.argv[2:4]))
