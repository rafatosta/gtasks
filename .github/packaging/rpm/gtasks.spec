# The package has no changelog section to take the build date from.
%global source_date_epoch_from_changelog 0

Name:           gtasks
# build.sh writes the version declared in meson.build here.
Version:        0
Release:        1%{?dist}
Summary:        Organize local and Google tasks

License:        GPL-3.0-or-later
URL:            https://github.com/rafatosta/gtasks
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch

BuildRequires:  meson
BuildRequires:  gettext
BuildRequires:  glib2-devel
BuildRequires:  python3-devel
BuildRequires:  pkgconfig(gtk4)
BuildRequires:  pkgconfig(libadwaita-1) >= 1.8
BuildRequires:  pkgconfig(gtksourceview-5) >= 5.10
BuildRequires:  pkgconfig(libspelling-1)
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib

Requires:       python3-gobject
# Provides cairo-1.0.typelib, which GTK needs and does not pull in.
Requires:       gobject-introspection
Requires:       gtk4
Requires:       libadwaita >= 1.8
Requires:       gtksourceview5 >= 5.10
Requires:       libspelling
Requires:       libsecret
Requires:       hicolor-icon-theme
Recommends:     gnome-online-accounts

%description
GTasks brings local lists and Google Tasks together in an adaptive
application for GNOME. Local lists work offline, without an account.

%prep
%autosetup

%build
%meson
%meson_build

%install
%meson_install
%py3_shebang_fix %{buildroot}%{_bindir}/gtasks
%find_lang %{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/io.github.rafatosta.gtasks.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/io.github.rafatosta.gtasks.metainfo.xml

%files -f %{name}.lang
%license LICENSE
%doc README.md
%{_bindir}/gtasks
%{_datadir}/gtasks/
%{_datadir}/applications/io.github.rafatosta.gtasks.desktop
%{_datadir}/glib-2.0/schemas/io.github.rafatosta.gtasks.gschema.xml
%{_datadir}/icons/hicolor/scalable/apps/io.github.rafatosta.gtasks.svg
%{_metainfodir}/io.github.rafatosta.gtasks.metainfo.xml
