#!/usr/bin/env bash
# Empacota o YooFree desktop como .app + .dmg + .zip para macOS.
#
# Precisa rodar NO macOS (PyInstaller nao faz cross-compile): use um Mac ou o
# runner macOS do GitHub Actions (.github/workflows/desktop-macos.yml).
#
# Requer: python3 com PySide6/av/numpy/PyInstaller instalados.
# `iconutil`, `sips`, `codesign`, `hdiutil` e `ditto` ja vem no sistema.
#
# Uso:
#   bash packaging/build-macos.sh [saida.dmg]
#
# Variaveis:
#   ARCH      arm64 (padrao no Mac Apple Silicon) | x86_64
#   VERSION   sobrescreve a versao lida de yoofree.__version__
#   SKIP_TEST 1 pula o smoke test do executavel
#
# O app vai assinado com assinatura *ad-hoc* (`-`), que roda em qualquer Mac
# sem conta de desenvolvedor. Sem notarizacao (exige conta paga), o Gatekeeper
# avisa na primeira abertura: Ajustes do Sistema > Privacidade e Seguranca >
# "Abrir Mesmo Assim" (ou `xattr -dr com.apple.quarantine YooFree.app`).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PY="${PYTHON:-python3}"
ROOT="$(cd .. && pwd)"

VERSION="${VERSION:-$("$PY" -c 'import yoofree; print(yoofree.__version__)')}"
ARCH="${ARCH:-$(uname -m)}"
OUT_DMG="${1:-$ROOT/YooFree-${VERSION}-${ARCH}.dmg}"
OUT_ZIP="$ROOT/YooFree-${VERSION}-${ARCH}.zip"

BUILD="$ROOT/build/macos"
DIST="$BUILD/dist"
APP="$DIST/YooFree.app"
ICONSET="$BUILD/YooFree.iconset"
ICNS="$BUILD/YooFree.icns"
BUNDLE_ID="br.yoofree.app"
MIN_MACOS="12.0"

rm -rf "$BUILD"
mkdir -p "$BUILD" "$ICONSET"

echo ":: YooFree $VERSION ($ARCH) para macOS"
echo ":: icone (SVG -> .icns)"
# QtSvg ja e dependencia do app: nao precisa de rsvg-convert/inkscape.
QT_QPA_PLATFORM=offscreen "$PY" - "$ROOT/assets/icon.svg" "$ICONSET" <<'EOF'
import pathlib
import sys

from PySide6.QtCore import QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

svg_path, out_dir = sys.argv[1], pathlib.Path(sys.argv[2])
app = QGuiApplication([])
renderer = QSvgRenderer(svg_path)
if not renderer.isValid():
    raise SystemExit(f"SVG invalido: {svg_path}")

sizes = {
    "icon_16x16.png": 16,
    "icon_16x16@2x.png": 32,
    "icon_32x32.png": 32,
    "icon_32x32@2x.png": 64,
    "icon_128x128.png": 128,
    "icon_128x128@2x.png": 256,
    "icon_256x256.png": 256,
    "icon_256x256@2x.png": 512,
    "icon_512x512.png": 512,
    "icon_512x512@2x.png": 1024,
}
for name, px in sizes.items():
    img = QImage(px, px, QImage.Format_ARGB32)
    img.fill(0)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    if not img.save(str(out_dir / name)):
        raise SystemExit(f"falha ao salvar {name}")
EOF
iconutil -c icns "$ICONSET" -o "$ICNS"

echo ":: PyInstaller (onedir + .app)"
# os wheels do PyAV guardam as libs do FFmpeg num diretorio irmao 'av.libs'
AV_LIBS="$("$PY" - <<'EOF'
import pathlib
import av

libs = pathlib.Path(av.__file__).resolve().parent.parent / "av.libs"
print(libs if libs.is_dir() else "")
EOF
)"
# bash 3.2 do macOS quebra em "${EXTRA[@]}" com set -u quando a lista esta
# vazia: usa a expansao condicional ${EXTRA[@]+...} abaixo.
EXTRA=()
if [ -n "$AV_LIBS" ]; then EXTRA=(--add-binary "$AV_LIBS/*:av.libs"); fi

# PyAV novo nao importa numpy no topo, entao o PyInstaller nao o detecta
"$PY" -m PyInstaller --noconfirm --clean --onedir --windowed \
  --name YooFree \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --icon "$ICNS" \
  --distpath "$DIST" --workpath "$BUILD/work" --specpath "$BUILD" \
  --collect-submodules yoofree --collect-data yoofree \
  --collect-binaries av --collect-data av \
  --hidden-import numpy \
  --collect-submodules keyring --copy-metadata keyring \
  ${EXTRA[@]+"${EXTRA[@]}"} \
  --exclude-module tkinter --exclude-module gi \
  main.py > "$BUILD/pyinstaller.log" 2>&1 || { tail -40 "$BUILD/pyinstaller.log"; exit 1; }

[ -d "$APP" ] || { echo "PyInstaller nao gerou $APP"; tail -20 "$BUILD/pyinstaller.log"; exit 1; }

echo ":: Info.plist"
PLIST="$APP/Contents/Info.plist"
plist_set() {  # $1=tipo $2=chave $3=valor
  /usr/libexec/PlistBuddy -c "Delete :$2" "$PLIST" >/dev/null 2>&1 || true
  /usr/libexec/PlistBuddy -c "Add :$2 $1 $3" "$PLIST"
}
plist_set string CFBundleName "YooFree"
plist_set string CFBundleDisplayName "YooFree"
plist_set string CFBundleShortVersionString "$VERSION"
plist_set string CFBundleVersion "1"
plist_set string CFBundleIdentifier "$BUNDLE_ID"
plist_set string LSApplicationCategoryType "public.app-category.video"
plist_set string LSMinimumSystemVersion "$MIN_MACOS"
plist_set string NSHumanReadableCopyright "GPL-3.0-or-later - github.com/Wennington123/YooFree"
# macOS 15+ pede permissao de rede local; sem esta string o sistema nao mostra
# o pedido e o app nao alcanca a camera na LAN.
plist_set string NSLocalNetworkUsageDescription \
  "O YooFree se conecta a sua camera (RTSP) na rede local para mostrar o video."

echo ":: assinatura ad-hoc (obrigatoria no Apple Silicon, gratuita)"
# Depois de mexer no Info.plist a assinatura do PyInstaller fica invalida:
# assinar por ULTIMO, senao o Gatekeeper acusa app corrompido.
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

if [ "${SKIP_TEST:-0}" != 1 ]; then
  echo ":: smoke test (Qt + FFmpeg carregam de dentro do .app)"
  QT_QPA_PLATFORM=offscreen YOOFREE_PLAYER=av \
    "$APP/Contents/MacOS/YooFree" --selftest
fi

echo ":: DMG (arrastar para Aplicativos)"
STAGE="$BUILD/dmg"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -a "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
mkdir -p "$(dirname "$OUT_DMG")"
rm -f "$OUT_DMG"
hdiutil create -volname "YooFree $VERSION" -srcfolder "$STAGE" \
  -ov -format UDZO -quiet "$OUT_DMG"

echo ":: ZIP (mantem a assinatura e os symlinks)"
rm -f "$OUT_ZIP"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$OUT_ZIP"

echo
echo "gerado: $OUT_DMG  ($(du -h "$OUT_DMG" | cut -f1))  versao $VERSION  arch $ARCH"
echo "gerado: $OUT_ZIP  ($(du -h "$OUT_ZIP" | cut -f1))"
