# Fedora / RHEL-family package. Used by GitHub CI and by COPR (enable "internet access during builds":
# the app's own Python libraries are installed with pip into /usr/lib/luxwave).
%global debug_package %{nil}
%global __requires_exclude_from ^/usr/lib/luxwave/.*$
%global __provides_exclude_from ^/usr/lib/luxwave/.*$

Name:           luxwave
Version:        0.2.2
Release:        1%{?dist}
Summary:        RGB lighting and AIO screen control for Linux
License:        GPL-3.0-or-later
URL:            https://github.com/leventeberry/luxwave
Source0:        %{url}/archive/v%{version}/luxwave-%{version}.tar.gz
ExclusiveArch:  x86_64

BuildRequires:  python3-devel
BuildRequires:  python3-pip
BuildRequires:  python3-setuptools
Requires:       python(abi) = %{python3_version}
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4
Requires:       libadwaita
Requires:       libusb1
Requires:       fontconfig
Requires:       /usr/bin/ffmpeg
Recommends:     openrgb

%description
One app for fans, motherboard, AIO cooler, cables, RAM, keyboard and mouse lighting, plus live themes for
AIO cooler screens. Native drivers for hardware other Linux tools don't support yet, and everything OpenRGB supports.
The AIO screen needs the full ffmpeg from RPM Fusion (Fedora's ffmpeg-free has no H.264 encoder).

%prep
%autosetup -n luxwave-%{version}

%build

%install
packaging/stage.sh %{buildroot}

%post
udevadm control --reload >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=hidraw --subsystem-match=usb >/dev/null 2>&1 || :

%files
%{_bindir}/luxwave
/usr/lib/luxwave/
/usr/lib/udev/rules.d/60-luxwave.rules
%{_datadir}/applications/io.github.leventeberry.Luxwave.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.leventeberry.Luxwave.svg
%{_datadir}/metainfo/io.github.leventeberry.Luxwave.metainfo.xml
%{_datadir}/licenses/luxwave/LICENSE
