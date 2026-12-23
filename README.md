# noping-linux

Use [NoPing](https://noping.com) on Linux, for Windows games you play through Steam and Proton.

NoPing itself runs under Wine. Its Windows network driver cannot run there, so this project replaces that one part: a small helper hands your game's connections to NoPing, and NoPing sends them through its own servers as usual.

> **Unofficial and experimental.** This project is not made, checked or approved by NoPing. NoPing may notice that one of its libraries was replaced (nothing here hides it) and could restrict your account. Until NoPing says otherwise, only use an account you can afford to lose.

## What works

Tested with real games on one PC: Fedora 45, GNOME, GE-Proton11-17, NoPing 4.2.61.62, December 2026.

| | |
|---|---|
| Installing NoPing, signing in (with Google too), connecting to a game | works |
| Path of Exile 2 from Steam | works, better ping |
| Marvel Rivals from Steam | works, better ping |
| TCP and UDP from a Windows test program | works: seen from NoPing's address instead of the home address |
| IPv6 | not supported, stays on the normal internet |

### Which Linux systems

| System | Get | Status |
|---|---|---|
| Fedora 45 | `.rpm` | **works with games** |
| Ubuntu 24.04 and 26.04 | `.deb` | installs, NoPing opens; no game tried yet |
| Debian 13 | `.deb` | installs, NoPing opens; no game tried yet |
| Arch | `PKGBUILD` | installs, NoPing opens; no game tried yet |
| Linux Mint 22, Pop!_OS 24.04, other Ubuntu relatives | `.deb` | should work, not tried |
| Manjaro, EndeavourOS, CachyOS, other Arch relatives | `PKGBUILD` | should work, not tried |
| Bazzite, Silverblue | `.rpm` with `rpm-ostree` | may work, not tried |
| Others with systemd and glibc 2.38 or newer | `.tar.gz` | may work; the installer checks what is missing |
| Debian 12, Ubuntu 22.04, Mint 21 and older | | too old for GE-Proton 11 |
| SteamOS (Steam Deck), NixOS, systems without systemd | | not supported |

"NoPing opens" was checked in clean virtual machines: the package installs, NoPing's installer and NoPing itself open, and a test program's connections are picked up. Nobody has signed in and played there yet. If you do, please [say how it went](https://github.com/ayoubkrmt/noping-linux/issues).

## Install

You need a 64-bit PC and **Steam as a normal package**, not Flatpak or Snap. On Ubuntu, the Steam in the App Center is a Snap: use the `.deb` from [steampowered.com](https://store.steampowered.com/about/) instead. NoPing takes about 1.5 GB in your home folder, and close to 3 GB of memory while it starts.

**1. Download NoPing** for Windows from [noping.com](https://noping.com). Leave the file in Downloads.

**2. Install this app.** The files are in [Releases](https://github.com/ayoubkrmt/noping-linux/releases/latest).

Fedora: open the `.rpm`, or run

```bash
sudo dnf install ~/Downloads/noping-linux-*.x86_64.rpm
```

Ubuntu, Debian and relatives (the first line allows the 32-bit libraries NoPing's installer needs):

```bash
sudo dpkg --add-architecture i386 && sudo apt update
sudo apt install ~/Downloads/noping-linux_*_amd64.deb
```

Arch and relatives (needs the [multilib](https://wiki.archlinux.org/title/Official_repositories#multilib) repository, like Steam):

```bash
mkdir noping-linux && cd noping-linux
curl -L --remote-name-all https://github.com/ayoubkrmt/noping-linux/releases/latest/download/{PKGBUILD,noping-linux.install}
makepkg -si
```

Bazzite, Silverblue: `rpm-ostree install ~/Downloads/noping-linux-*.x86_64.rpm`, then restart the PC.

Anything else: the installer lists what is missing before it changes anything.

```bash
tar -xzf ~/Downloads/noping-linux-*-linux-x86_64.tar.gz && cd noping-linux-*/
sudo ./install.sh
```

**3. Open NoPing Linux** from your app menu. The first time, it
- downloads [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom) (600 MB) if Steam does not have it yet,
- asks for your password once, to switch on the helper,
- finds NoPing's installer in Downloads and opens it. Click through it.

## Play

1. Open **NoPing Linux**. Sign in the first time; the sign-in page opens in your normal browser.
2. In NoPing, pick your game and connect.
3. Start the game from Steam. It is picked up by itself.

**The order matters:** connect in NoPing first, then start the game. A game that is already running is left alone, because its address would change in the middle of a session.

To check it, right-click the app's icon and choose **What goes through NoPing**, or run `noping-game status`. `-> NoPing` means NoPing carries that connection. `-> normal internet` means it does not, with the reason.

### Commands

| Command | |
|---|---|
| `noping-linux` | open NoPing |
| `noping-linux stop` | close NoPing, also when it hangs |
| `noping-game status` | what goes through NoPing right now |
| `noping-game off` / `on` | stop or resume capturing. To compare your ping, switch and restart the game |
| `noping-game COMMAND...` | start a game that is not from Steam (Lutris, Heroic...) |
| `noping-game attach` | take over a Steam game that is already running, new connections only |

NoPing recognises games by their Windows program name. For a native Linux game, give it that name: `NOPING_EXE=game.exe noping-game COMMAND...`

## If it does not work

| You see | Do this |
|---|---|
| `NoPing running: no` | Open NoPing Linux. If it is open but still says `no` after a minute, run `noping-linux stop` and open it again. That happened in 1 of 4 test starts. |
| `Connected in NoPing for: nothing` | Pick the game in NoPing and connect. |
| `... was started before NoPing was connected` | Restart the game. |
| `normal internet (not carried by NoPing)` | NoPing itself chose not to carry that connection. |
| `the helper is not running` | Open NoPing Linux, it offers to switch the helper on. Details: `journalctl -u 'noping-helper@*'` |
| NoPing does not open | Look in `~/.local/share/noping-linux/logs/app.log` |

If NoPing or the helper stops, the connections it was carrying drop, and new ones use the normal internet. Only one user at a time can use it on a PC.

## Update and remove

Install a newer package the same way, with your games closed. To remove everything:

```bash
noping-linux remove                  # NoPing, your sign-in and its settings, in your home folder
# then the program:
sudo dnf remove noping-linux         # Fedora
sudo apt purge noping-linux          # Ubuntu, Debian
sudo pacman -Rns noping-linux-bin    # Arch
sudo ./install.sh --remove           # installed from the .tar.gz
```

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

- **The app** (`noping-linux`): the first-run setup, then starts NoPing.
- **NoPing in a sandbox** (`noping.sh`, `scripts/`): Wine inside bubblewrap. It cannot see your home directory. It has its own network, so it cannot reach services on your PC's localhost either.
- **The library** (`shim/`): on Windows, NoPing talks to its network driver through `nfapi.dll`. Wine is told, with its normal override setting, to use the one built here. It reports your game's connections to NoPing in the same way, and carries out what NoPing answers.
- **The helper** (`helper/`, service `noping-helper@<your user ID>`): runs as your user with one extra right, `CAP_NET_ADMIN`. Its firewall rules exist only while a captured game runs. Local and private addresses, and the game's files, are never touched.
- **Automatic pick-up:** every half second the helper looks for newly started Steam games, and takes one in when NoPing is connected for its program name.

### What it does with NoPing's software

- NoPing's files are not changed, and none of them are in this repository. `shim/exports.txt` only lists the function names of `nfapi.dll`, so that NoPing finds them.
- It does not touch NoPing's account, payment or trial checks. You need a valid NoPing account.
- Nothing is hidden from NoPing. The library writes a log to `C:\NoPingShim\shim.log` in NoPing's Windows folder (`~/.local/share/noping-linux/home/pfx/drive_c`).

Do not share the folder `~/.local/share/noping-linux`: it holds your NoPing sign-in. Logs can hold the addresses you connected to.

## Build and test

```bash
shim/build.sh                # the capture library (downloads the Zig compiler into build/)
packaging/build.sh           # the .rpm, the .deb and the .tar.gz, into build/dist/ (uses podman)
sudo ./install.sh            # or install straight from this folder

shim/test/run.sh             # the library against a fake NoPing, no internet needed
helper/test/run.sh           # the helper in throwaway networks: no root, no NoPing, about 20 seconds

# a Windows program through Steam's real launch chain; needs NoPing connected to Path of Exile
helper/test/wine.sh PathOfExileSteam.exe auto
```

The last one asks api.ipify.org and Google's STUN server which address they see. It does not print your home address. `./noping-linux` also runs straight from this folder, once the helper is installed.

## Notes for developers

- NoPing decides by program name. Its rules arrive through `nf_setRulesEx`; for Path of Exile they name `pathofexile.exe` and `pathofexilesteam.exe`. TCP is redirected to a proxy inside NoPing, UDP packets are handed to it one by one.
- NoPing's installer is a 32-bit program, so Wine needs the 32-bit system libraries; the package brings them.
- Ubuntu 24.04 and newer only let listed programs make sandboxes. The packages add an AppArmor rule for this one (`packaging/noping-linux.apparmor`); it lifts that single limit and nothing else.
- SELinux on Fedora does not let `pasta` start programs from special folders such as `~/.cache`.
- Replacing `nfapi.dll` in NoPing's folder does not work: its updater restores the original. The Wine override leaves the file alone.
- Wine opens connections in `wineserver`, and the game may hold one only much later. Path of Exile 2 does this. The relay waits up to about 0.1 s for the real owner, then assumes the program NoPing is connected for in that game's group.
- `steam-launch-wrapper` moves a game to its own cgroup (`app-steam-app<ID>-<pid>.scope`). `noping-game` turns that off for the games it starts, otherwise they would escape the capture.

## Credits and licence

MIT, see [LICENSE](LICENSE). The sandbox (`scripts/common.sh`) comes from [femoral/exitlag-linux](https://github.com/femoral/exitlag-linux). The driver's data layouts were documented by that project and by [murdoockds/exitlag-relay](https://github.com/murdoockds/exitlag-relay). Both are MIT: [LICENSE.exitlag-linux](LICENSE.exitlag-linux), [LICENSE.exitlag-relay](LICENSE.exitlag-relay).

The name NoPing belongs to its owner and is used here only to say what this works with.
