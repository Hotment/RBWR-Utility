pkgname=rbwr-overlay
pkgver=2.4.2.r18.a0285cd
pkgrel=1
pkgdesc="A desktop app for calculating things in RBWR on Roblox"
arch=('x86_64')
url="https://github.com/Hotment/RBWR-Utility"
license=('MIT')
depends=(
  'skia-sharp'
  'ttf-dejavu'
)
makedepends=('git' 'dotnet-sdk-8.0' 'dotnet-sdk' 'dotnet-runtime')
provides=('RbwrOverlay')
source=("$pkgname::git+https://github.com/Hotment/RBWR-Utility.git")
sha256sums=('SKIP')

options=('!strip')

pkgver() {
  cd "$srcdir/$pkgname" || exit

  local tag
  tag=$(git tag --list 'v[0-9]*' | sort -V | tail -n1)

  printf '%s.r%s.%s' \
    "${tag#v}" \
    "$(git rev-list --count "$tag"..HEAD)" \
    "$(git rev-parse --short HEAD)"
}

build() {
  cd "$srcdir/$pkgname" || exit

  dotnet publish \
    RbwrOverlay/RbwrOverlay.UI/RbwrOverlay.UI.csproj \
    -c Release \
    -r linux-x64 \
    --self-contained true \
    -p:IsManagedBuild=true \
    -p:PublishSingleFile=true \
    -p:IncludeNativeLibrariesForSelfExtract=true \
    -p:EnableCompressionInSingleFile=true \
    -p:Product="RBWR APRM Calculator" \
    -p:AssemblyTitle="RBWR APRM Calculator" \
    -p:Title="RBWR APRM Calculator" \
    -p:Description="Realistic Boiling Water Reactor Transparent APRM & Thermal Calculator Overlay" \
    -p:Company="Hotment" \
    -p:Authors="Hotment" \
    -p:Copyright="Copyright (C) 2026 Hotment" \
    -p:IncludeSourceRevisionInInformationalVersion=false \
    -p:DebugType=none \
    -p:DebugSymbols=false \
    -o "$srcdir/publish"
}

package() {
  cd "$srcdir/$pkgname" || exit

  install -Dm755 "$srcdir/publish/RbwrOverlay" \
    "$pkgdir/usr/bin/RbwrOverlay"

  local desktop='[Desktop Entry]
Categories=Utility
Comment=RBWR APRM Calculator
Exec=RbwrOverlay
Icon=RbwrOverlay
Name=RBWR Desktop Overlay
Terminal=false
Type=Application'

  printf '%s\n' "$desktop" >"$srcdir/publish/rbwr-overlay.desktop"

  install -Dm644 "$srcdir/publish/rbwr-overlay.desktop" \
    "$pkgdir/usr/share/applications/rbwr-overlay.desktop"

  install -Dm644 "$srcdir/$pkgname/RbwrOverlay/RbwrOverlay.UI/Assets/icon.png" \
    "$pkgdir/usr/share/icons/hicolor/256x256/apps/RbwrOverlay.png"

  install -Dm644 "$srcdir/$pkgname/LICENSE" \
    "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
