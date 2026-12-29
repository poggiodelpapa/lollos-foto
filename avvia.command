#!/bin/zsh
# Doppio clic per avviare Lollos Foto: parte il server locale e si apre il browser.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
# messaggi nella lingua del Mac: italiano o inglese
LINGUA=$(defaults read -g AppleLanguages 2>/dev/null | grep -oE '"?(it|en)\b' | head -1 | tr -d '" ')
dico() { [ "$LINGUA" = it ] && echo "$1" || echo "$2"; }

if [ ! -x .venv/bin/python ]; then
  dico "Prima installazione: preparo l'ambiente Python…" "First run: setting up the Python environment…"
  # 3.14: onnxruntime non ha ancora pacchetti per il 3.15
  PY=$(command -v python3.14 || command -v python3)
  "$PY" -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt || {
    dico "Installazione non riuscita. Premi un tasto per chiudere." "Setup failed. Press a key to close."; read -k1; exit 1; }
fi
for t in exiftool ffmpeg; do
  command -v $t >/dev/null || dico "Attenzione: manca $t (installalo con: brew install $t)" "Warning: $t is missing (install it with: brew install $t)"
done

exec .venv/bin/python -m lollos
