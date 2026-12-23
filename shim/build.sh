#!/usr/bin/env bash
# Builds the capture library into build/wine-dlls. The compiler (Zig, from PyPI) is downloaded into
# build/venv the first time; nothing is installed on the system.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -x build/venv/bin/python ]] && build/venv/bin/python -c 'import ziglang' 2>/dev/null ||
  { python3 -m venv build/venv && build/venv/bin/python -m pip install -q --disable-pip-version-check ziglang==0.17.1; }
python3 -I - <<'PY'
import re
src = open("shim/nfapi.c").read() + open("shim/traffic.inc").read()
have = set(re.findall(r"\bshim_(nf_\w+)\s*\(", src))
stubs, defs = [], ["LIBRARY nfapi", "EXPORTS"]
for line in open("shim/exports.txt"):
    _, sym = line.split()
    name = re.match(r"\??(nf_\w+?)(@|$)", sym).group(1)
    if name not in have: stubs.append(name)
    defs.append(f'  "{sym}"={"shim_" if name in have else "stub_"}{name}')
open("shim/stubs.inc", "w").write("".join(f"STUB({n})\n" for n in dict.fromkeys(stubs)))
open("shim/nfapi.def", "w").write("\n".join(defs) + "\n")
PY
export ZIG_GLOBAL_CACHE_DIR=$PWD/build/zig-cache ZIG_LOCAL_CACHE_DIR=$PWD/build/zig-cache
build/venv/bin/python -m ziglang cc -target x86_64-windows-gnu -O2 -Wall -shared -o build/nfapi.dll \
  shim/nfapi.c shim/nfapi.def -lws2_32

# Mark it as a Wine-supplied DLL (what winebuild --builtin does), so "nfapi=b" finds it.
python3 -I - <<'PY'
import os
d = bytearray(open("build/nfapi.dll", "rb").read()); tag = b"Wine builtin DLL\0"
assert int.from_bytes(d[0x3c:0x40], "little") >= 0x40 + 32
d[0x40:0x40 + 32] = tag.ljust(32, b"\0")
os.makedirs("build/wine-dlls/x86_64-windows", exist_ok=True)
open("build/wine-dlls/x86_64-windows/nfapi.new", "wb").write(d)
os.replace("build/wine-dlls/x86_64-windows/nfapi.new", "build/wine-dlls/x86_64-windows/nfapi.dll")  # a running NoPing keeps the old one
PY
build/venv/bin/python -m ziglang cc -target x86_64-windows-gnu -O2 -Wl,--subsystem,windows -o build/idle.exe shim/idle.c
mv -f build/idle.exe build/wine-dlls/idle.exe

# for the tests: a fake NoPing (shim/test) and a "game" (helper/test)
mkdir -p build/fake
build/venv/bin/python -m ziglang cc -target x86_64-windows-gnu -O2 -o build/fake/fake.exe shim/test/fake.c -lws2_32
build/venv/bin/python -m ziglang cc -target x86_64-windows-gnu -O2 -include stdlib.h -o build/winclient.exe helper/test/winclient.c -lws2_32
rm -f build/*.pdb build/nfapi.lib
echo "built: $PWD/build/wine-dlls"
