#!/usr/bin/bash
# Installs noping-linux for the whole system. Fedora has a package instead (packaging/, GitHub releases).
#   shim/build.sh && sudo ./install.sh     into /usr/local
#   sudo ./install.sh --remove             undo
# The package is made with it too: DESTDIR=... PREFIX=/usr
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
P=${PREFIX:-/usr/local}; D=${DESTDIR:-}; L=$P/libexec/noping-linux; U=$P/lib/systemd/system
[[ -n $D || $EUID == 0 ]] || { echo "run with sudo" >&2; exit 1; }
if [[ ${1:-} == --remove ]]; then
  systemctl stop 'noping-helper@*.service' || true
  rm -f /etc/systemd/system/multi-user.target.wants/noping-helper@*.service "$U/noping-helper@.service"
  rm -f "$P/bin/noping-linux" "$P/bin/noping-game" "$P/share/applications/noping-linux.desktop" \
    "$P/share/icons/hicolor/scalable/apps/noping-linux.svg" "$P/share/metainfo/io.github.ayoubkrmt.noping_linux.metainfo.xml"
  rm -rf "${L:?}" /var/lib/noping-helper
  systemctl daemon-reload; echo "removed; NoPing itself is still in ~/.local/share/noping-linux"; exit
fi
W=build/wine-dlls; [[ -f $W/x86_64-windows/nfapi.dll && -f $W/idle.exe ]] || { echo "run shim/build.sh first" >&2; exit 1; }
put() { install -D -m "$1" "$2" "$D$3"; }
put 755 noping-linux "$L/noping-linux"; put 755 noping.sh "$L/noping.sh"
put 644 scripts/common.sh "$L/scripts/common.sh"; put 755 scripts/callback.py "$L/scripts/callback.py"
for f in relay.py noping-game; do put 755 helper/$f "$L/helper/$f"; done
for f in ctl.py broker.py; do put 644 helper/$f "$L/helper/$f"; done
put 644 $W/x86_64-windows/nfapi.dll "$L/wine-dlls/x86_64-windows/nfapi.dll"; put 644 $W/idle.exe "$L/wine-dlls/idle.exe"
mkdir -p "$D$P/bin" "$D$U"
ln -sfn ../libexec/noping-linux/noping-linux "$D$P/bin/noping-linux"
ln -sfn ../libexec/noping-linux/helper/noping-game "$D$P/bin/noping-game"
sed "s|@LIB@|$L|" packaging/noping-helper@.service >"$D$U/noping-helper@.service"; chmod 644 "$D$U/noping-helper@.service"
put 644 packaging/noping-linux.desktop "$P/share/applications/noping-linux.desktop"
put 644 packaging/noping-linux.svg "$P/share/icons/hicolor/scalable/apps/noping-linux.svg"
put 644 packaging/io.github.ayoubkrmt.noping_linux.metainfo.xml "$P/share/metainfo/io.github.ayoubkrmt.noping_linux.metainfo.xml"
if [[ -z $D ]]; then
  restorecon -R "$L" "$U/noping-helper@.service" 2>/dev/null || true
  systemctl daemon-reload; echo "installed: open NoPing Linux from your app menu, or run noping-linux"
fi
