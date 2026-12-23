# noping-linux

Use [NoPing](https://noping.com) on Linux, for Windows games you play through Steam and Proton.

NoPing itself runs under Wine. Its Windows network driver cannot run there, so this project replaces that one part: a small helper hands your game's connections to NoPing, and NoPing sends them through its own servers as usual.

> **Unofficial and experimental.** This project is not made, checked or approved by NoPing. NoPing may notice that one of its libraries was replaced (nothing here hides it) and could restrict your account. Until NoPing says otherwise, only use an account you can afford to lose.

## What works

Tested on one PC: Fedora 45, GNOME, GE-Proton11-17, NoPing 4.2.61.62, December 2026.

| | |
|---|---|
| Installing NoPing, signing in (with Google too), connecting to a game | works |
| Path of Exile 2 from Steam, no launch option | works: login and game server are both reached through NoPing |
| TCP and UDP from a Windows test program | works: seen from NoPing's address instead of the home address |
| Lower ping | **not measured yet** |
| Marvel Rivals and other games | not tested |
| IPv6 | not supported, stays on the normal internet |

## Requirements

- A Linux system with systemd, cgroup v2, nftables and an X display (XWayland is fine). Python 3.11 or newer.
- **Steam as a normal package**, not Flatpak or Snap, with its files in `~/.local/share/Steam`.
- **[GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom#installation)** in `~/.local/share/Steam/compatibilitytools.d`. NoPing runs with its Wine. Your games can use any Proton version.
- A NoPing account, and the Windows installer from [noping.com](https://noping.com).
- About 3 GB of disk space.

Fedora:

```bash
sudo dnf install git bubblewrap passt nftables iproute python3 curl
```

Debian and Ubuntu (not tested):

```bash
sudo apt install git bubblewrap passt nftables iproute2 python3 python3-venv curl
```

## Install

Put the folder where it can stay: the helper remembers its place.

```bash
git clone https://github.com/ayoubkrmt/noping-linux.git
cd noping-linux

# 1. Build the capture library (downloads the Zig compiler into build/)
shim/build.sh

# 2. Install NoPing into its own Windows folder. Click through its installer.
#    If its last page offers to launch NoPing, untick that: it has to be started as shown below.
./noping.sh install ~/Downloads/NoPingSetupV4.exe

# 3. Install the helper as a system service (the only part that goes outside this folder)
sudo helper/install.sh "$USER"
```

## Play

1. Start NoPing: `./start-noping.sh`. The first time, sign in; the sign-in page opens in your normal browser.
2. In NoPing, pick your game and connect.
3. Start the game from Steam. It is picked up by itself.

**The order matters:** connect in NoPing first, then start the game. A game that is already running is left alone, because its address would change in the middle of a session.

Check it:

```bash
noping-game status
```

This lists the game's connections. `-> NoPing` means NoPing carries it. `-> normal internet` means it does not, with the reason.

### Commands

| Command | |
|---|---|
| `noping-game status` | what goes through NoPing right now |
| `noping-game off` / `on` | stop or resume capturing. To compare your ping, switch and restart the game |
| `noping-game COMMAND...` | start a game that is not from Steam (Lutris, Heroic...) |
| `noping-game attach` | take over a Steam game that is already running, new connections only |
| `./noping.sh kill` | stop NoPing if it hangs |

NoPing recognises games by their Windows program name. For a native Linux game, give it that name: `NOPING_EXE=game.exe noping-game COMMAND...`

## If it does not work

| You see | Do this |
|---|---|
| `NoPing running: no` | Start it with `./start-noping.sh`; it does not start with the PC. If it is open but still says `no` after a minute, run `./noping.sh kill` and start it again. That happened in 1 of 4 test starts. |
| `Connected in NoPing for: nothing` | Pick the game in NoPing and connect. |
| `... was started before NoPing was connected` | Restart the game. |
| `normal internet (not carried by NoPing)` | NoPing itself chose not to carry that connection. |
| `the helper is not running` | `sudo systemctl restart noping-helper`, then look at `journalctl -u noping-helper` |
| `GE-Proton not found` | Install GE-Proton for Steam. Fedora's own Wine 11.23 hangs while setting up. |
| `Failed to start command or shell: Permission denied` | On Fedora, SELinux blocks this in special folders such as `~/.cache`. Use a normal folder in your home directory. |
| You moved the folder | Run `sudo helper/install.sh "$USER"` again. |

Do not restart or reinstall the helper while a game is running: that cuts the game's connections.

If NoPing or the helper stops, the connections it was carrying drop, and new ones use the normal internet.

## Update and remove

```bash
# update, with NoPing and your games closed
git pull && shim/build.sh && sudo helper/install.sh "$USER"

# remove the helper
sudo helper/install.sh --remove
```

Then delete the folder. That also removes NoPing and your sign-in.

## How it works

```
game (Steam/Proton)
  |   has its own cgroup; nftables picks up only that group's traffic
  v
helper/relay.py       system service: finds the program name behind each connection
  |   helper/broker.py passes the connection into NoPing's private network
  v
shim/ (nfapi.dll)     tells NoPing: "PathOfExileSteam.exe wants to reach 203.0.113.5"
  v
NoPing                decides, and sends it through its servers
```

- **NoPing in a sandbox** (`noping.sh`, `scripts/`): Wine inside bubblewrap. It cannot see your home directory. It has its own network, so it cannot reach services on your PC's localhost either.
- **The library** (`shim/`): on Windows, NoPing talks to its network driver through `nfapi.dll`. Wine is told, with its normal override setting, to use the one built here. It reports your game's connections to NoPing in the same way, and carries out what NoPing answers.
- **The helper** (`helper/`): runs as your user with one extra right, `CAP_NET_ADMIN`. Its firewall rules exist only while a captured game runs. Local and private addresses, and the game's files, are never touched.
- **Automatic pick-up:** every half second the helper looks for newly started Steam games, and takes one in when NoPing is connected for its program name.

### What it does with NoPing's software

- NoPing's files are not changed, and none of them are in this repository. `shim/exports.txt` only lists the function names of `nfapi.dll`, so that NoPing finds them.
- It does not touch NoPing's account, payment or trial checks. You need a valid NoPing account.
- Nothing is hidden from NoPing. The library writes a log to `C:\NoPingShim\shim.log` in NoPing's Windows folder (`state/home/pfx/drive_c`).

Do not share the `state/` folder: it holds your NoPing sign-in. Logs can hold the addresses you connected to.

## Tests

```bash
shim/test/run.sh      # the library against a fake NoPing, no internet needed
helper/test/run.sh    # the helper in throwaway networks: no root, no NoPing, about 20 seconds

# a Windows program through Steam's real launch chain; needs NoPing connected to Path of Exile
helper/test/wine.sh PathOfExileSteam.exe auto
```

The last one asks api.ipify.org and Google's STUN server which address they see. It does not print your home address.

## Notes for developers

- NoPing decides by program name. Its rules arrive through `nf_setRulesEx`; for Path of Exile they name `pathofexile.exe` and `pathofexilesteam.exe`. TCP is redirected to a proxy inside NoPing, UDP packets are handed to it one by one.
- Replacing `nfapi.dll` in NoPing's folder does not work: its updater restores the original. The Wine override leaves the file alone.
- Wine opens connections in `wineserver`, and the game may hold one only much later. Path of Exile 2 does this. The relay waits up to about 0.1 s for the real owner, then assumes the program NoPing is connected for in that game's group.
- `steam-launch-wrapper` moves a game to its own cgroup (`app-steam-app<ID>-<pid>.scope`). `noping-game` turns that off for the games it starts, otherwise they would escape the capture.

## Credits and licence

MIT, see [LICENSE](LICENSE). The sandbox (`scripts/common.sh`) comes from [femoral/exitlag-linux](https://github.com/femoral/exitlag-linux). The driver's data layouts were documented by that project and by [murdoockds/exitlag-relay](https://github.com/murdoockds/exitlag-relay). Both are MIT: [LICENSE.exitlag-linux](LICENSE.exitlag-linux), [LICENSE.exitlag-relay](LICENSE.exitlag-relay).

The name NoPing belongs to its owner and is used here only to say what this works with.
