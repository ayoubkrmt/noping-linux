#!/usr/bin/bash
# A real Windows program (winclient.c, built by shim/build.sh) started with noping-game through the same
# chain as a Steam game: launch wrapper, reaper, Steam's container, Proton. Uses its own Proton folder in build/.
# The home address is never printed. usage: wine.sh [EXE NAME] [auto]   auto: without noping-game, as Steam starts it with no launch option
h=$(readlink -f "$(dirname "$0")/.."); exe=${1:-PathOfExileSteam.exe}; S=~/.local/share/Steam
for d in "$S"/compatibilitytools.d/GE-Proton*; do P=$d; done
R=$S/steamapps/common/SteamLinuxRuntime_4/_v2-entry-point; T=$h/../build/proton-test; mkdir -p "$T/My Game"
T=$(readlink -f "$T"); cp "$h/../build/winclient.exe" "$T/My Game/$exe"
web=$(getent ahostsv4 api.ipify.org | awk '{print $1; exit}'); stun=$(getent ahostsv4 stun.l.google.com | awk '{print $1; exit}')
home=$(curl -4 -s --max-time 8 http://api.ipify.org)
export STEAM_LAUNCH_WRAPPER_SCOPE=1 SteamAppId=999999 SteamGameId=999999 STEAM_COMPAT_APP_ID=999999 PROTON_USE_XALIA=0 UMU_ID=1
export STEAM_COMPAT_DATA_PATH=$T STEAM_COMPAT_CLIENT_INSTALL_PATH=$S STEAM_COMPAT_INSTALL_PATH="$T/My Game" STEAM_COMPAT_TOOL_PATHS=$P:${R%/*}
g=("${NOPING_GAME_CMD:-noping-game}"); [[ ${2:-} == auto ]] && g=()
out="$T/result.txt"; rm -f "$out"
timeout 100 "${g[@]}" "$S/steamrt64/steam-launch-wrapper" -- "$S/steamrt64/reaper" SteamLaunch AppId=999999 -- \
  "$R" --verb=waitforexitandrun -- "$P/proton" waitforexitandrun "$T/My Game/$exe" "$web" api.ipify.org "$stun" "Z:${out//\//\\}" 2>&1 | grep -a '^noping-game'
echo "$exe:"; tr -d '\r' <"$out" | sed "s/${home//./\\.}/HOME ADDRESS/g; s/^/  /"
