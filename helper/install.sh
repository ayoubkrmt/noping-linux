#!/usr/bin/bash
# Installs the helper. This folder must stay where it is: run it again after moving it. Run with sudo:  sudo helper/install.sh USER     undo: sudo helper/install.sh --remove
#   /usr/local/libexec/noping-helper/   the programs (owned by root, so that only root can change them)
#   /usr/local/bin/noping-game          the command: status, on, off, and starting games that are not from Steam
#   /etc/systemd/system/noping-helper.service   runs as USER with one extra right, CAP_NET_ADMIN
set -euo pipefail
here=$(readlink -f "$(dirname "$0")"); lib=/usr/local/libexec/noping-helper; unit=/etc/systemd/system/noping-helper.service
((EUID == 0)) || { echo "run with sudo" >&2; exit 1; }
if [[ ${1:-} == --remove ]]; then
  systemctl disable --now noping-helper.service || true
  rm -f $unit /usr/local/bin/noping-game $lib/relay.py $lib/ctl.py /var/lib/noping-helper/off
  rmdir $lib /var/lib/noping-helper 2>/dev/null || true
  systemctl daemon-reload; echo removed; exit
fi
user=${1:?usage: install.sh USER}; id "$user" >/dev/null
install -d -o root -g root -m 755 $lib
install -o root -g root -m 755 "$here/relay.py" "$here/ctl.py" $lib/
install -o root -g root -m 755 "$here/noping-game" /usr/local/bin/noping-game
cat >$unit <<UNIT
[Unit]
Description=Sends games through NoPing (noping-game)
After=network.target

[Service]
User=$user
ExecStart=$lib/relay.py --broker "$(readlink -f "$here/..")/state/run/broker.sock" --control /run/noping-helper/control.sock --state /var/lib/noping-helper
ExecStopPost=$lib/relay.py --cleanup
AmbientCapabilities=CAP_NET_ADMIN
CapabilityBoundingSet=CAP_NET_ADMIN
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
RuntimeDirectory=noping-helper
RuntimeDirectoryMode=0700
StateDirectory=noping-helper
Restart=on-failure
RestartSec=2
Nice=-5

[Install]
WantedBy=multi-user.target
UNIT
restorecon -R $lib /usr/local/bin/noping-game $unit 2>/dev/null || true
systemctl daemon-reload; systemctl enable noping-helper.service; systemctl restart noping-helper.service
sleep 1; systemctl --no-pager --lines=5 status noping-helper.service | head -12
