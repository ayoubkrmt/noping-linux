# Built by packaging/build-rpm.sh. nfapi.dll and idle.exe are Windows programs, compiled from shim/ by shim/build.sh.
%global debug_package %{nil}
%global __os_install_post %{nil}
Name:           noping-linux
Version:        0.1.0
Release:        1
Summary:        Send your Steam games through NoPing (unofficial)
License:        MIT
URL:            https://github.com/ayoubkrmt/noping-linux
Source0:        %{name}-%{version}.tar.gz
ExclusiveArch:  x86_64
BuildRequires:  systemd-rpm-macros
Requires:       bubblewrap passt nftables iproute python3 >= 3.11 systemd polkit procps-ng
Requires:       zenity curl tar gzip xdg-utils xdg-user-dirs
# what GE-Proton's Wine takes from the system; 32-bit too, for NoPing's installer
Requires:       glibc(x86-64) freetype(x86-64) fontconfig(x86-64) gnutls(x86-64) dbus-libs(x86-64)
Requires:       libX11(x86-64) libXext(x86-64) libXcursor(x86-64) libXi(x86-64) libXrandr(x86-64)
Requires:       libXrender(x86-64) libXfixes(x86-64) libXinerama(x86-64) libXcomposite(x86-64) libXxf86vm(x86-64)
Requires:       libglvnd-glx(x86-64) libglvnd-egl(x86-64) vulkan-loader(x86-64)
Requires:       glibc(x86-32) freetype(x86-32) fontconfig(x86-32) gnutls(x86-32) dbus-libs(x86-32)
Requires:       libX11(x86-32) libXext(x86-32) libXcursor(x86-32) libXi(x86-32) libXrandr(x86-32)
Requires:       libXrender(x86-32) libXfixes(x86-32) libXinerama(x86-32) libXcomposite(x86-32) libXxf86vm(x86-32)
Requires:       libglvnd-glx(x86-32) libglvnd-egl(x86-32) vulkan-loader(x86-32)
Requires:       libgcrypt mesa-dri-drivers mesa-vulkan-drivers

%description
Runs the Windows program NoPing under Wine and sends the Windows games you play
through Steam and Proton to it. Unofficial: not made, checked or approved by
NoPing. You need a NoPing account and its Windows installer.

%prep
%setup -q

%install
DESTDIR=%{buildroot} PREFIX=/usr ./install.sh

%post
%systemd_post noping-helper@.service

%preun
if [ $1 -eq 0 ]; then
  systemctl stop 'noping-helper@*.service' >/dev/null 2>&1 || :
  rm -f /etc/systemd/system/multi-user.target.wants/noping-helper@*.service
fi

%posttrans
# an update takes effect now, unless a game is using the helper (its firewall table exists only then)
nft list table ip noping >/dev/null 2>&1 || systemctl try-restart 'noping-helper@*.service' >/dev/null 2>&1 || :

%files
%license LICENSE LICENSE.exitlag-linux LICENSE.exitlag-relay
%doc README.md
%{_bindir}/noping-linux
%{_bindir}/noping-game
%{_libexecdir}/noping-linux/
%{_unitdir}/noping-helper@.service
%{_datadir}/applications/noping-linux.desktop
%{_datadir}/icons/hicolor/scalable/apps/noping-linux.svg
%{_datadir}/metainfo/io.github.ayoubkrmt.noping_linux.metainfo.xml
