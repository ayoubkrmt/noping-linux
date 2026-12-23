#!/usr/bin/bash
# Makes the packages from the current files, into build/dist: .rpm, .deb, and a ready-built .tar.gz for other
# systems, which is also what packaging/arch/PKGBUILD installs. Needs podman (rpmbuild and dpkg-deb run in containers).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."; v=$(sed -n 's/^Version: *//p' packaging/noping-linux.spec); n=noping-linux-$v
shim/build.sh; out=$PWD/build/dist; rm -rf "$out"; mkdir -p "$out"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/$n" "$T/deb"
container() { local image=$1; shift; podman run --rm --security-opt label=disable -v "$T:/w" -w /w "$image" bash -c "$*"; }
{ git ls-files -z | grep -zv '^packaging/arch/'; printf '%s\0' build/wine-dlls/idle.exe build/wine-dlls/x86_64-windows/nfapi.dll; } | tar -c --null -T - | tar -x -C "$T/$n"
tar -c --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$(git log -1 --format=%ct -- . ':!packaging/arch')" -C "$T" "$n" | gzip -9n >"$out/$n-linux-x86_64.tar.gz"
cp "$out/$n-linux-x86_64.tar.gz" "$T/$n.tar.gz"; cp packaging/noping-linux.spec "$T/"
# Debian and Ubuntu: the libraries GE-Proton's Wine takes from the system, 64-bit and 32-bit
libs=""; for a in amd64 i386; do for l in libc6 libfreetype6 libfontconfig1 "libgnutls30t64|libgnutls30" libdbus-1-3 libx11-6 libxext6 libxcursor1 libxi6 libxrandr2 libxrender1 libxfixes3 libxinerama1 libxcomposite1 libxxf86vm1 libgl1 libegl1 libvulkan1; do
  libs+="${l//|/:$a | }:$a, "; done; done
APPARMOR=1 DESTDIR=$T/deb PREFIX=/usr "$T/$n/install.sh"; mkdir "$T/deb/DEBIAN"; cp packaging/deb/* "$T/deb/DEBIAN/"
sed -i "s/@VERSION@/$v/; s/@LIBS@/${libs}libgl1-mesa-dri, mesa-vulkan-drivers/" "$T/deb/DEBIAN/control"
install -D -m 644 README.md "$T/deb/usr/share/doc/noping-linux/README.md"; cat LICENSE LICENSE.exitlag-linux LICENSE.exitlag-relay >"$T/deb/usr/share/doc/noping-linux/copyright"
container docker.io/library/debian:12 "dpkg-deb --root-owner-group -Zxz --build deb noping-linux_${v}_amd64.deb" >/dev/null & d=$!
container registry.fedoraproject.org/fedora:45 'dnf -q -y install rpm-build systemd-rpm-macros >/dev/null 2>&1; rpmbuild -bb --define "_topdir /w/rpm" --define "_sourcedir /w" noping-linux.spec' >"$T/rpm.log" 2>&1 || { tail -20 "$T/rpm.log"; exit 1; }
wait $d; cp "$T"/*.deb "$T"/rpm/RPMS/x86_64/*.rpm "$out/"; (cd "$out"; sha256sum *; ls -la | tail -n +4)
