#!/usr/bin/bash
# Installs noping-linux for the whole system, on systems without a package for it.
#   sudo ./install.sh             into /usr/local (from the source: run shim/build.sh first)
#   sudo ./install.sh --remove    undo
# The packages are made with it too: DESTDIR=... PREFIX=/usr (APPARMOR=1: with the rule Ubuntu needs)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
P=${PREFIX:-/usr/local}; D=${DESTDIR:-}; L=$P/libexec/noping-linux; U=$P/lib/systemd/system
[[ -n $D || $EUID == 0 ]] || { echo "run with sudo" >&2; exit 1; }
if [[ ${1:-} == --remove ]]; then
  systemctl stop 'noping-helper@*.service' || true
  rm -f /etc/systemd/system/multi-user.target.wants/noping-helper@*.service "$U/noping-helper@.service"
  rm -f "$P/bin/noping-linux" "$P/bin/noping-game" "$P/share/applications/noping-linux.desktop" \
    "$P/share/icons/hicolor/scalable/apps/noping-linux.svg" "$P/share/metainfo/io.github.ayoubkrmt.noping_linux.metainfo.xml"
  if [[ -f /etc/apparmor.d/noping-linux ]]; then apparmor_parser -R /etc/apparmor.d/noping-linux 2>/dev/null || true; rm -f /etc/apparmor.d/noping-linux; fi
  rm -rf "${L:?}" /var/lib/noping-helper
  systemctl daemon-reload; echo "removed; NoPing itself is still in ~/.local/share/noping-linux"; exit
fi
if [[ -z $D ]]; then   # say everything that is missing at once
  miss=()
  [[ -d /run/systemd/system ]] || miss+=("systemd (as the running init system)")
  [[ -f /sys/fs/cgroup/cgroup.controllers ]] || miss+=("cgroup v2")
  for c in bwrap:bubblewrap pasta:passt nft:nftables ip:iproute2 zenity:zenity pkexec:polkit curl:curl pgrep:procps xdg-open:xdg-utils tar:tar; do
    PATH=$PATH:/usr/sbin:/sbin command -v "${c%:*}" >/dev/null || miss+=("${c%:*} (package ${c#*:})")
  done
  /usr/bin/python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null || miss+=("/usr/bin/python3, 3.11 or newer")
  libc=$(getconf GNU_LIBC_VERSION 2>/dev/null | cut -d' ' -f2); [[ $(printf '%s\n' 2.38 "${libc:-0}" | sort -V | head -1) == 2.38 ]] || miss+=("glibc 2.38 or newer, for GE-Proton (this system has ${libc:-another C library})")
  [[ -e /lib/ld-linux.so.2 ]] || miss+=("the 32-bit system libraries (Steam uses them too)")
  if ((${#miss[@]})); then echo "Missing on this system:" >&2; printf '  - %s\n' "${miss[@]}" >&2; echo "Install these with your package manager, then run this again." >&2; exit 1; fi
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
if [[ -n ${APPARMOR:-} || ( -z $D && -f /etc/apparmor.d/abi/4.0 ) ]]; then
  mkdir -p "$D/etc/apparmor.d"; sed "s|@LIB@|$L|" packaging/noping-linux.apparmor >"$D/etc/apparmor.d/noping-linux"; chmod 644 "$D/etc/apparmor.d/noping-linux"
  [[ -n $D ]] || apparmor_parser -r /etc/apparmor.d/noping-linux 2>/dev/null || true
fi
if [[ -z $D ]]; then
  restorecon -R "$L" "$U/noping-helper@.service" 2>/dev/null || true
  systemctl daemon-reload; echo "installed: open NoPing Linux from your app menu, or run noping-linux"
fi
