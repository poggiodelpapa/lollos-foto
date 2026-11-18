#!/bin/zsh
# Doppio clic per avviare Lollos Foto: parte il server locale e si apre il browser.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ ! -x .venv/bin/python ]; then
  echo "Prima installazione: preparo l'ambiente Python…"
  # 3.14: onnxruntime non ha ancora pacchetti per il 3.15
  PY=$(command -v python3.14 || command -v python3)
  "$PY" -m venv .venv &&.venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt || {
    echo "Installazione non riuscita."; read -k1 "?Premi un tasto per chiudere."; exit 1; }
fi
for t in exiftool ffmpeg; do
  command -v $t >/dev/null || echo "Attenzione: manca $t (installalo con: brew install $t)"
done

exec .venv/bin/python -m lollos
