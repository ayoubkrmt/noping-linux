#!/usr/bin/bash
# Tests the helper in throwaway networks with made-up addresses. No root, no internet, no NoPing.
# usage: run.sh [PART...]   parts: launch two steam attach wine off   default: all, side by side
here=$(readlink -f "$(dirname "$0")")
PATH=$PATH:/usr/sbin:/sbin  # Debian keeps nft there, outside the normal search path
if [[ ${1:-} != inside ]]; then
  parts=("$@"); (($#)) || parts=(launch two steam attach wine off); D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; pid=(); bad=0
  for p in "${parts[@]}"; do unshare -U --map-user="$(id -u)" --map-group="$(id -g)" --keep-caps -n -m "$0" inside "$p" >"$D/$p" 2>&1 </dev/null & pid+=($!); done
  for i in "${!parts[@]}"; do wait "${pid[i]}" || bad=1; echo "#### ${parts[i]}"; cat "$D/${parts[i]}"; done
  ((bad)) && { echo "SOME FAILED"; exit 1; }; echo "ALL PASSED"; exit
fi
h=$here/..; T=$(mktemp -d); export NOPING_CONTROL=$T/ctl NOPING_TEST_APPID=$$; fail=0
trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$T"' EXIT
unshare -n sleep 1000 & srv=$!; sleep 0.4
ip link set lo up; ip link add v0 type veth peer name v1 netns $srv; ip link set v0 up
ip addr add 192.168.50.2/24 dev v0; ip addr add 192.168.50.3/24 dev v0; ip route add default via 192.168.50.1
nsenter -t $srv -n sh -c 'ip link set lo up; ip link set v1 up; ip addr add 192.168.50.1/24 dev v1; ip addr add 203.0.113.5/32 dev lo; ip addr add 203.0.113.6/32 dev lo'
nsenter -t $srv -n python3 -I "$here/server.py" >"$T/server" 2>&1 &
python3 -I "$here/fake_library.py" >"$T/lib" 2>&1 & lib=$!
python3 -I "$h/broker.py" "$T/broker" & brk=$!
mkdir "$T/state"; /usr/bin/python3 -I "$h/relay.py" --appid $$ --broker "$T/broker" --control "$T/ctl" --state "$T/state" >"$T/relay" 2>&1 & rly=$!
sleep 1.2
DIRECT=192.168.50.2 NOPING=192.168.50.3   # the address the "internet" sees
game() { local name=$1; shift; timeout 50 "$h/noping-game" bash -c 'exec -a "$0" python3 -I "$@"' "S:\\games\\My Game\\$name" "$here/game.py" "$@" 2>&1; }
steam() { local name=$1; shift; timeout 50 "$here/as_steam.sh" bash -c 'exec -a "$0" python3 -I "$@"' "S:\\games\\My Game\\$name" "$@" 2>&1; }
later='import time, sys, runpy; time.sleep(1.5); sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")'
ok() { if eval "$2"; then echo "   ok   $1"; else echo "   FAIL $1"; fail=1; fi; }
case $2 in
launch)
  echo "== game through NoPing"; game TestGame.exe $NOPING || fail=1
  ok "NoPing was told the program's name" 'grep -q "tcp.*TestGame.exe.*203.0.113.5.*7001" $T/lib && grep -q "udp.*TestGame.exe" $T/lib'
  echo "== name with spaces"; game "Two Words.exe" $NOPING quick || fail=1; ok "name passed on" 'grep -q "Two%20Words.exe" $T/lib'
  echo "== NOPING_EXE"; NOPING_EXE=Native.exe game linuxgame $NOPING quick || fail=1; ok "name passed on" 'grep -q "Native.exe" $T/lib'
  echo "== unknown program name: normal internet"; game linuxgame $DIRECT quick || fail=1
  echo "== NoPing refuses: normal internet"; game refuseme.exe $DIRECT quick || fail=1
  echo "== another program, not started with noping-game"; python3 -I "$here/game.py" $DIRECT quick || fail=1
  sleep 3; ok "rules are gone when no game runs" '! nft list table ip noping >/dev/null 2>&1' ;;
two)
  echo "== two games at once, the first ends"; (game First.exe $NOPING quick >/dev/null) & sleep 0.3; game TestGame.exe $NOPING || fail=1 ;;
steam)
  echo "== Steam game NoPing is connected for, no launch option"; steam TestGame.exe -c "$later" "$here/game.py" $NOPING || fail=1
  ok "taken in by itself" 'grep -q "game started: TestGame.exe" $T/relay'
  echo "== the same with spaces in the name"; steam "Two Words.exe" -c "$later" "$here/game.py" $NOPING quick || fail=1
  echo "== Steam game NoPing is not connected for"; steam Other.exe -c "$later" "$here/game.py" $DIRECT quick || fail=1 ;;
attach)
  echo "== attach to a game that is already playing"; steam Old.exe "$here/session.py" $DIRECT $NOPING "$T/go" & ses=$!
  for _ in {1..100}; do [[ -e $T/go.ready ]] && break; sleep 0.1; done; python3 -I $h/ctl.py attach >/dev/null; touch "$T/go"; wait $ses || fail=1 ;;
wine)
  echo "== real Windows programs under Wine"
  for d in ~/.local/share/Steam/compatibilitytools.d/GE-Proton*/files; do W=$d; done
  export WINEPREFIX=$T/pfx WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
  "$W/bin/wine" wineboot -u >/dev/null 2>&1; "$W/bin/wineserver" -w; G="$WINEPREFIX/drive_c/My Game"; mkdir -p "$G"
  for x in TestGame.exe:$NOPING Other.exe:$DIRECT; do
    cp "$h/../build/winclient.exe" "$G/${x%:*}"
    timeout 40 "$here/as_steam.sh" bash -c 'sleep 1; exec "$@"' "C:\\My Game\\${x%:*}" "$W/bin/wine" "C:\\My Game\\${x%:*}" late 203.0.113.5 7001 ${x#*:} >"$T/out" 2>/dev/null || fail=1; tr -d '\r' <"$T/out" | grep . || fail=1
  done; grep -E 'tcp|udp' "$T/relay" ;;
off)
  echo "== switched off"; python3 -I $h/ctl.py off; game TestGame.exe $DIRECT quick || fail=1; python3 -I $h/ctl.py on
  echo "== NoPing not running"; kill $brk; wait $brk 2>/dev/null; game TestGame.exe $DIRECT quick || fail=1
  echo "== status"; python3 -I $h/ctl.py status | tail -4
  echo "== helper stopped"; kill $rly; wait $rly 2>/dev/null; ok "nothing left behind" '! nft list table ip noping >/dev/null 2>&1 && ! ip rule | grep -q 0x4e50 && [[ -z $(ip route show table 4750 2>/dev/null) ]]'
  game TestGame.exe $DIRECT quick || fail=1 ;;
*) echo "unknown part $2"; fail=1 ;;
esac
grep -iE "traceback|error|housekeeping|watch:|exception" "$T/relay" "$T/lib" "$T/server" | head; ((fail)) && tail -5 "$T/relay"; exit $fail
