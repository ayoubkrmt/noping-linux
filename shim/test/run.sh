#!/usr/bin/env bash
# Test build/nfapi.dll against a fake NoPing (fake.c) in the sandbox, no network.
cd "$(dirname "$0")/../.."; export EXITLAG_STATE=$PWD/state-test
for d in "$HOME"/.local/share/Steam/compatibilitytools.d/GE-Proton*/files; do export NOPING_WINE=$d; done
source scripts/common.sh; resolve_deps; mkdir -p "$STATE/run" "$SBX_HOME"
cp build/nfapi.dll build/fake/nfapi.dll
rm -f "$SBX_HOME/pfx/drive_c/NoPingShim/shim.log"
SBX_SYSTEM+=(--ro-bind "$PWD/build/wine-dlls" /shim-dlls --ro-bind "$PWD/build/fake" /fake --ro-bind "$PWD/shim/test" /shim-test)
EXITLAG_EXTRA_ENV="WINEDLLOVERRIDES=mscoree,mshtml=;nfapi=n" sbx_run offline "wine /fake/fake.exe & python3 -I /shim-test/client.py; wineserver -k; wait"
echo "== library log"; tail -${1:-14} "$SBX_HOME/pfx/drive_c/NoPingShim/shim.log" | cut -c1-150
