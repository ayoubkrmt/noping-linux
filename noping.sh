#!/usr/bin/env bash
# Runs NoPing under Wine in a sandbox (scripts/common.sh, taken from github.com/femoral/exitlag-linux,
# MIT) that cannot see your home directory, with its own network namespace (pasta) so it reaches the
# internet but not services on this PC's localhost.
#
#   ./noping.sh install INSTALLER.exe   create the Wine prefix and run NoPing's installer
#   ./noping.sh run                     start NoPing; a report is written when it closes
#   ./noping.sh kill                    stop everything in the sandbox
#   ./noping.sh report                  rewrite the report only (state/report.txt)
#   ./noping.sh prefix                  only create the Wine prefix
#   ./noping.sh selftest                check the sandbox itself (no NoPing needed)
#
#   ./noping.sh installed | running     exit status only
#   ./noping.sh wine                    the Wine it uses (GE-Proton), nothing if there is none
#
# noping-linux is the friendly way in; it calls this. Everything NoPing writes goes to
# ~/.local/share/noping-linux (EXITLAG_STATE: another folder, another copy).
set -euo pipefail
self=$(readlink -f "$0")
export EXITLAG_DEPS=${EXITLAG_DEPS:-host}   # common.sh can also use Nix; not tested with NoPing
export EXITLAG_STATE=${EXITLAG_STATE:-$HOME/.local/share/noping-linux}
source "$(dirname "$self")/scripts/common.sh"
report=$STATE/report.txt
dlls=$ROOT/wine-dlls; [[ -d $dlls ]] || dlls=$ROOT/build/wine-dlls   # installed, or a source folder
# The newest GE-Proton: Steam's, or the one noping-linux downloaded. Fedora's own Wine 11.23 hangs while
# creating a prefix (2026-12-22).
if [[ -z ${NOPING_WINE:-} ]]; then
  NOPING_WINE=$(for d in "$STATE"/wine/GE-Proton*/files "$HOME"/.local/share/Steam/compatibilitytools.d/GE-Proton*/files; do
    p=${d%/files}; if [[ -x $d/bin/wine ]]; then printf '%s\t%s\n' "${p##*/}" "$d"; fi; done | sort -V | tail -1 | cut -f2)
fi
export NOPING_WINE
# NoPing brings Microsoft's C++ runtime; Wine's own lacks functions it calls.
overrides="mscoree,mshtml=;msvcp140,msvcp140_atomic_wait,vcruntime140,vcruntime140_1=n,b"
case ${1:-} in install|run|prefix) [[ -n $NOPING_WINE ]] || die "GE-Proton not found: install it for Steam, or start noping-linux, which downloads it" ;; esac

program() { find "$SBX_HOME/pfx/drive_c" -iname 'noping*.exe' -not -iname '*unins*' -not -iname '*setup*' -printf '%s %P\n' 2>/dev/null | sort -rn | head -1 | cut -d' ' -f2-; }

# Wine supplies its own nfapi.dll, through Wine's normal override setting. NoPing's files stay as they are
# and nothing is hidden from it. NOPING_SHIM=0: without it (NoPing opens, but captures nothing).
use_library() {
  [[ ${NOPING_SHIM:-1} != 0 ]] || return 0
  SBX_SYSTEM+=(--ro-bind "$dlls" /shim-dlls)
  overrides="$overrides;nfapi=b"; EXITLAG_EXTRA_ENV="${EXITLAG_EXTRA_ENV:-} WINEDLLPATH=/shim-dlls"
}

# Re-run ourselves inside a private network namespace, once. No host ports are forwarded in or
# out, and the gateway address does not lead to this PC's localhost.
isolate() {
  [[ -n ${NOPING_NETNS:-} ]] && return
  command -v pasta >/dev/null || die "'pasta' not found: install the package passt"
  # Sign-in links are opened from out here: inside the namespace we look like root, which browsers
  # refuse.
  mkdir -p "$SBX_HOME" "$STATE/run"
  resolve_deps
  trap 'stop_url_bridge' EXIT
  start_url_bridge
  local rc=0
  # started through bash: Ubuntu's AppArmor rules let pasta start programs from /usr/bin only
  NOPING_NETNS=1 pasta --config-net --no-map-gw -t none -u none -T none -U none -q -- "$(command -v bash)" "$self" "$@" || rc=$?
  exit $rc
}

write_report() {
  local c=$SBX_HOME/pfx/drive_c
  [[ -d $c ]] || die "no Wine prefix yet: run install first"
  {
    echo "NoPing under Wine, $(date '+%F %T'), $(${NOPING_WINE:+$NOPING_WINE/bin/}wine --version)"
    echo; echo "== NoPing program files"
    find "$c" -ipath '*noping*' -iname '*.exe' -printf '%P  %s bytes\n' | head -30
    echo; echo "== capture drivers and their libraries"
    find "$c" \( -iname '*nfapi*' -o -iname '*ndis*api*' -o -iname '*windivert*' -o -iname '*wintun*' \
      -o -iname '*netfilter*' -o \( -ipath '*noping*' -iname '*.sys' \) \) -printf '%P  %s bytes\n' | sort -u
    echo; echo "== driver services registered"
    grep -aoiE '^\[System\\\\(CurrentControlSet|ControlSet001)\\\\Services\\\\[^]\\]*(nop|nf|ndis|divert|wintun)[^]\\]*\]' \
      "$SBX_HOME/pfx/system.reg" | sort -u || true
    echo; echo "== log files (names only: they may hold account details)"
    find "$c" -ipath '*noping*' -iname '*.log' -printf '%P  %s bytes\n' | head -20
    echo; echo "== last Wine errors"
    local last; last=$(ls -t "$STATE"/logs/*.log 2>/dev/null | head -1)
    [[ -n $last ]] && grep -aE ':err:|:fixme:|Unhandled|driver' "$last" | sort | uniq -c | sort -rn | head -25 |
      sed -E 's/[[:alnum:]._%+-]+@[[:alnum:].-]+/<email>/g; s/(token|password|key)=[^ ]*/\1=<removed>/gi'
  } >"$report" || true
  echo "report: $report" >&2
}

# Inside the network: the other end of the sign-in relay (scripts/callback.py).
start_callback() {
  python3 -I "$ROOT/scripts/callback.py" inner "$STATE/run/callback.sock" & CALLBACK_PID=$!
  python3 -I "$ROOT/helper/broker.py" "$STATE/run/broker.sock" & BROKER_PID=$!
  trap 'kill $CALLBACK_PID $BROKER_PID 2>/dev/null; rm -f "$STATE/run/callback.sock" "$STATE/run/broker.sock"' EXIT
}

cmd=${1:-help}
case $cmd in
  install)
    inst=$(readlink -f "${2:?usage: $0 install INSTALLER.exe}"); [[ -f $inst ]] || die "not found: $inst"
    isolate install "$inst"
    resolve_deps; mkdir -p "$SBX_HOME" "$STATE/logs" "$STATE/run"
    cp -f "$inst" "$SBX_HOME/setup.exe"
    start_callback; use_library   # the installer can start NoPing itself
    EXITLAG_WINEDEBUG=err+all sbx_run online "wine $IN_HOME/setup.exe; wineserver -w" 2>&1 | tee "$STATE/logs/install-$(date +%H%M%S).log" || true
    rm -f "$SBX_HOME/setup.exe"
    write_report ;;
  run)
    [[ ${NOPING_SHIM:-1} == 0 || -f $dlls/x86_64-windows/nfapi.dll ]] || die "the capture library is missing: run shim/build.sh first"
    isolate run
    resolve_deps; mkdir -p "$STATE/logs" "$STATE/run"
    [[ -z $(sandbox_pids) ]] || die "already running: $0 kill stops it"
    exe=$(program); [[ -n $exe ]] || die "NoPing's program was not found: run install first"
    echo "starting C:/$exe" >&2
    start_callback; use_library
    printf -v q %q "C:/$exe"
    EXITLAG_WINEDEBUG=${NOPING_WINEDEBUG:-err+all} sbx_run online "wine $q; wineserver -w" 2>&1 | tee "$STATE/logs/run-$(date +%H%M%S).log" || true
    write_report ;;
  installed) [[ -n $(program) ]] ;;
  running) [[ -n $(sandbox_pids) ]] ;;
  wine) echo "$NOPING_WINE" ;;
  report) write_report ;;
  selftest)
    isolate selftest
    start_callback
    resolve_deps
    sbx_run online "ls /home; [ -e $HOME ] && echo 'BAD: real home visible' || echo 'ok: real home hidden'
      (exec 3<>/dev/tcp/1.1.1.1/443) 2>/dev/null && echo 'ok: internet' || echo 'BAD: no internet'
      getent hosts example.com >/dev/null && echo 'ok: DNS' || echo 'BAD: no DNS'
      (exec 3<>/dev/tcp/127.0.0.1/${NOPING_PROBE:-631}) 2>/dev/null && echo 'BAD: host localhost reachable' || echo 'ok: host localhost closed'
      ${NOPING_URLTEST:+(timeout 8 python3 -I -m http.server --bind 127.0.0.1 42999 >/dev/null 2>&1 &) ; sleep 1; $IN_HOME/.bin/xdg-open '$NOPING_URLTEST'; sleep 3}
      true" ;;
  prefix)
    isolate prefix
    resolve_deps; mkdir -p "$SBX_HOME" "$STATE/logs" "$STATE/run"
    EXITLAG_WINEDEBUG=err+all sbx_run online "wine wineboot -u; wine cmd /c ver; wineserver -w; date +%T" ;;
  kill)
    read -ra p <<<"$(sandbox_pids)"; if ((${#p[@]})); then kill "${p[@]}"; echo stopped; else echo "not running"; fi ;;
  *) sed -n '2,18p' "$self" ;;
esac
