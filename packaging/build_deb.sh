#!/usr/bin/env bash
set -euo pipefail

version=${1:?Usage: bash packaging/build_deb.sh VERSION}
package="eis-gold-studio_${version}_amd64"
stage="build/$package"
install -d "$stage"/{DEBIAN,usr/lib/eis-gold-studio,usr/bin,usr/share/applications,usr/share/pixmaps,usr/share/doc/eis-gold-studio}
cp -a dist/eis-gold-studio/. "$stage/usr/lib/eis-gold-studio/"
ln -sfn ../lib/eis-gold-studio/eis-gold-studio "$stage/usr/bin/eis-gold-studio"
install -m 644 assets/1.png "$stage/usr/share/pixmaps/eis-gold-studio.png"
install -m 644 LICENSE "$stage/usr/share/doc/eis-gold-studio/copyright"

cat > "$stage/usr/share/applications/eis-gold-studio.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=EIS Gold Studio
Comment=Analyze electrochemical impedance spectra
Exec=eis-gold-studio %f
Icon=eis-gold-studio
Terminal=false
Categories=Science;Chemistry;
EOF

cat > "$stage/DEBIAN/control" <<EOF
Package: eis-gold-studio
Version: $version
Architecture: amd64
Maintainer: Ali Afruz <a.a.afruz@gmail.com>
Section: science
Priority: optional
Installed-Size: $(du -sk "$stage/usr" | cut -f1)
Depends: libc6 (>= 2.39), libegl1, libgl1, libdbus-1-3, libfontconfig1, libglib2.0-0t64 | libglib2.0-0, libx11-xcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xfixes0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon-x11-0
Homepage: https://github.com/AliAfruz/EIS-studio
Description: Desktop analysis of electrochemical impedance spectra
 EIS Gold Studio performs equivalent-circuit fitting, model comparison,
 distribution of relaxation times screening and Mott-Schottky analysis.
EOF

dpkg-deb --root-owner-group -Zxz -z6 --build "$stage" "dist/$package.deb"
