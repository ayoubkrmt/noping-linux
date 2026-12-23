#!/usr/bin/bash
# The helper against the real, connected NoPing: a test program named EXE, captured in a throwaway
# network, looks up its public address (TCP and UDP). The home address is never printed. No root.
# usage: real.sh EXE
h=$(readlink -f "$(dirname "$0")/.."); exe=${1:-PathOfExileSteam.exe}; T=$(mktemp -d); export NOPING_CONTROL=$T/ctl
trap 'kill $(jobs -p) $hold 2>/dev/null; rm -rf "$T"' EXIT
n=$(pgrep -u "$USER" -f "^bash /.*/noping.sh run" | tail -1); [[ -n $n ]] || { echo "NoPing is not running"; exit 1; }
nsenter -t "$n" -U -n --preserve-credentials python3 -I "$h/broker.py" "$T/broker" </dev/null &
pasta --config-net --no-map-gw -t none -u none -T none -U none -q -- sleep 45.4750 </dev/null 2>/dev/null &
for _ in {1..30}; do sleep 0.1; hold=$(pgrep -u "$USER" -f "^sleep 45.4750"); [[ -n $hold ]] && break; done
in=(nsenter -t "$hold" -U -n --preserve-credentials)
"${in[@]}" /usr/bin/python3 -I "$h/relay.py" --broker "$T/broker" --control "$T/ctl" --uid "$(id -u)" >"$T/relay" 2>&1 </dev/null &
home=$("${in[@]}" python3 -I "$h/test/ask.py" print)
for name in "$exe" SomethingElse.exe; do
  unit=noping-game-test-$RANDOM.scope; mkfifo "$T/$unit"
  systemd-run --user --scope -q --unit="$unit" "${in[@]}" bash -c 'exec -a "$0" python3 -I "$@"' "S:\\x\\$name" "$h/test/ask.py" wait "$home" "$name" <"$T/$unit" &
  exec 3>"$T/$unit"; sleep 0.5; p=$(systemctl --user show -p ControlGroup --value "$unit")
  python3 -I "$h/ctl.py" capture "$p"; echo go >&3; exec 3>&-; wait $!
done
echo "helper's own view:"; python3 -I "$h/ctl.py" status | cut -c1-150
