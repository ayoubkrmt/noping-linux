#!/usr/bin/bash
# Makes build/noping-linux-VERSION-1.x86_64.rpm from the current files. Uses rpmbuild, in a Fedora container
# when it is not installed (needs podman).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."; v=$(sed -n 's/^Version: *//p' packaging/noping-linux.spec); n=noping-linux-$v
shim/build.sh
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/$n"
{ git ls-files -z; printf '%s\0' build/wine-dlls/idle.exe build/wine-dlls/x86_64-windows/nfapi.dll; } | tar -c --null -T - | tar -x -C "$T/$n"
tar -czf "$T/$n.tar.gz" -C "$T" "$n"; cp packaging/noping-linux.spec "$T/"
make='rpmbuild -bb --define "_topdir $T/rpm" --define "_sourcedir $T" "$T/noping-linux.spec"'
if command -v rpmbuild >/dev/null; then T=$T bash -c "$make"
else podman run --rm --security-opt label=disable -v "$T:/w" -e T=/w registry.fedoraproject.org/fedora:45 bash -c "dnf -q -y install rpm-build systemd-rpm-macros >/dev/null 2>&1; $make"; fi 2>&1 | grep -E '^(error|warning)|Wrote' || true
cp "$T"/rpm/RPMS/x86_64/*.rpm build/; ls -la "build/$n"-1.x86_64.rpm
