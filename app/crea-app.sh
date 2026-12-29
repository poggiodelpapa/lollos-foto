#!/bin/zsh
# Crea (o ricrea) "Lollos Foto.app" dove si trova già (/Applications o ~/Applications), così compare nel launcher e in Spotlight.
# Va rilanciato solo se sposti la cartella del progetto, cambi il logo o modifichi app/avviatore.m:
# il resto del programma l'app lo legge ogni volta da questa cartella.
set -e
PROGETTO="$(cd "$(dirname "$0")/.." && pwd)"
CARTELLA="$HOME/Applications"; [ -d "/Applications/Lollos Foto.app" ] && CARTELLA="/Applications"
DEST="${1:-$CARTELLA}/Lollos Foto.app"
LAVORO="$(mktemp -d)"
trap 'rm -rf "$LAVORO"' EXIT
APP="$LAVORO/Lollos Foto.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$LAVORO/Lollos.iconset"

# icona: il logo rotondo su un quadrato arrotondato del suo stesso blu, nelle proporzioni delle icone di macOS
"$PROGETTO/.venv/bin/python" - "$PROGETTO/web/img/logo.png" "$LAVORO/Lollos.iconset" <<'PY'
import sys
from PIL import Image, ImageDraw
logo = Image.open(sys.argv[1]).convert("RGBA")
blu = logo.getpixel((logo.width // 2, round(logo.height * 0.022)))[:3] + (255,)
k = 4                                     # disegno in grande e riduco: bordi puliti
mask = Image.new("L", (1024 * k, 1024 * k), 0)
ImageDraw.Draw(mask).rounded_rectangle((100 * k, 100 * k, 924 * k, 924 * k), radius=186 * k, fill=255)
mask = mask.resize((1024, 1024), Image.LANCZOS)
base = Image.new("RGBA", (1024, 1024), blu)
lato = 780
piccolo = logo.resize((lato, lato), Image.LANCZOS)
tondo = Image.new("L", (lato * k, lato * k), 0)   # tolgo il filo chiaro sul bordo esterno del logo
ImageDraw.Draw(tondo).ellipse((14 * k, 14 * k, (lato - 14) * k, (lato - 14) * k), fill=255)
base.paste(piccolo.convert("RGB"), ((1024 - lato) // 2, (1024 - lato) // 2), tondo.resize((lato, lato), Image.LANCZOS))
base.putalpha(mask)
for s in (16, 32, 128, 256, 512):
    for m in (1, 2):
        base.resize((s * m, s * m), Image.LANCZOS).save(f"{sys.argv[2]}/icon_{s}x{s}{'@2x' if m == 2 else ''}.png")
PY
iconutil -c icns "$LAVORO/Lollos.iconset" -o "$APP/Contents/Resources/Lollos.icns"

P="$APP/Contents/Info.plist"
plutil -create xml1 "$P"
metti() { plutil -insert "$1" "-$2" "$3" "$P"; }
metti CFBundleExecutable string "Lollos Foto"
metti CFBundleIdentifier string "local.lorenzo.lollos-foto"
metti CFBundleName string "Lollos Foto"
metti CFBundleDisplayName string "Lollos Foto"
metti CFBundleIconFile string "Lollos"
metti CFBundlePackageType string "APPL"
metti CFBundleShortVersionString string "1.0"
metti CFBundleVersion string "1"
metti CFBundleInfoDictionaryVersion string "6.0"
metti CFBundleDevelopmentRegion string "it"
metti LSMinimumSystemVersion string "12.3"
metti LSApplicationCategoryType string "public.app-category.photography"
metti NSHighResolutionCapable bool true
metti NSAppTransportSecurity json '{"NSAllowsLocalNetworking": true}'
metti NSDocumentsFolderUsageDescription string "Il programma e le miniature stanno in una cartella dentro Documenti."
metti NSDownloadsFolderUsageDescription string "In Download vengono salvate le copie modificate e gli zip da condividere."
metti NSRemovableVolumesUsageDescription string "Le foto e i video originali sono sull'hard disk esterno."
metti LollosProgetto string "$PROGETTO"

clang -O2 -fobjc-arc -Wall -mmacosx-version-min=12.3 -framework Cocoa -framework WebKit ${=LOLLOS_CFLAGS} \
      -o "$APP/Contents/MacOS/Lollos Foto" "$PROGETTO/app/avviatore.m"
codesign --force --sign - "$APP"

mkdir -p "$(dirname "$DEST")"
[ -d "$DEST" ] && rm -rf "$DEST"
ditto "$APP" "$DEST"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$DEST"
echo "Creata: $DEST"
