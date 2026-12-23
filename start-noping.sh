#!/usr/bin/bash
# Start NoPing. Connect to your game in it, then start the game from Steam.
exec "$(dirname "$(readlink -f "$0")")/noping.sh" run
