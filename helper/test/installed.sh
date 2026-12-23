#!/usr/bin/bash
# The installed helper on this PC, with NoPing connected. usage: installed.sh EXE
a=$(readlink -f "$(dirname "$0")")/ask.py; home=$(python3 -I "$a" print)
for n in "${1:-PathOfExileSteam.exe}" SomethingElse.exe; do
  LD_LIBRARY_PATH=/nonexistent noping-game bash -c 'exec -a "$0" python3 -I "$@"' "S:\\x\\$n" "$a" run "$home" "$n"; done
echo "  without noping-game:"; bash -c 'exec -a "$0" python3 -I "$@"' "S:\\x\\PathOfExileSteam.exe" "$a" run "$home" direct
