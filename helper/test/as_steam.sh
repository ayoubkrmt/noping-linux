#!/usr/bin/bash
# Runs COMMAND in a group named the way Steam names a game's. usage: as_steam.sh COMMAND...
unit=app-steam-app${NOPING_TEST_APPID:-1}-$$.scope
busctl --user -q call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager \
  StartTransientUnit 'ssa(sv)a(sa(sv))' "$unit" fail 1 PIDs au 1 $$ 0
for _ in {1..40}; do read -r cg </proc/$$/cgroup; [[ $cg == *"/$unit" ]] && break; sleep 0.05; done
exec "$@"
