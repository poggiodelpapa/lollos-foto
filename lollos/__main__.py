"""Avvio: `python -m lollos` (server + browser), `python -m lollos index`, `python -m lollos setup`."""
from __future__ import annotations

import sys
import threading
import time
import webbrowser

from . import config, db, jobs, ml


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    config.ensure_dirs()
    db.init()
    if cmd == "setup":
        ml.download_all()
        print("Modelli pronti.")
    elif cmd == "index":
        jobs.start_index()
        while jobs.job.state["running"]:
            s = jobs.job.snapshot()
            print(f"\r{s['label']} {s['done']}/{s['total']}   ", end="", flush=True)
            time.sleep(2)
        s = jobs.job.snapshot()
        print("\n", s["failed"] or s["result"])
    else:
        import socket

        import uvicorn
        port = config.load()["port"]
        url = f"http://127.0.0.1:{port}"
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:  # già avviata: apro solo il browser
                print(f"{config.APP_NAME} è già in esecuzione → {url}")
                webbrowser.open(url)
                return
        if ml.missing_files():
            print("Scarico i modelli per ricerca e volti (solo la prima volta)…")

            def download():
                try:
                    ml.download_all()
                except Exception as e:  # noqa: BLE001  (al prossimo avvio si riprova: i file a metà non restano)
                    print(f"Modelli non scaricati: {e}")
            threading.Thread(target=download, daemon=True).start()
        if "--no-browser" not in sys.argv:
            threading.Timer(1.2, lambda: webbrowser.open(url)).start()
        import atexit
        import os
        import signal
        freed = config.clear_session_cache()  # se l'ultima volta l'app è stata chiusa di colpo
        if freed:
            print(f"Cache dei video svuotata ({freed / 1e9:.1f} GB)")
        atexit.register(config.clear_session_cache)

        def on_close(*_):  # chiusura della finestra del Terminale: niente Ctrl+C, arriva SIGHUP
            config.clear_session_cache()
            os._exit(0)
        signal.signal(signal.SIGHUP, on_close)
        if "--app" in sys.argv:  # avviata da Lollos Foto.app: quando l'app si chiude, lo stdin finisce ed esco

            def follow_app():
                while os.read(0, 1024):
                    pass
                on_close()
            threading.Thread(target=follow_app, daemon=True).start()
        print(f"{config.APP_NAME} → {url}   (Ctrl+C o chiudi questa finestra per uscire)")
        uvicorn.run("lollos.server:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
