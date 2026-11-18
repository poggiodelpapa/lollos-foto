"""Finestra "Invia con SwissTransfer": il sito vero di SwissTransfer in una finestra di Lollos Foto.

Si avvia come processo separato (le finestre native vogliono il thread principale):
    python -m lollos.swisswin --zip <percorso> --name <nome> --count <n>

Cosa fa, e cosa no:
- carica https://www.swisstransfer.com così com'è: controlli anti-bot, codice via email e condizioni d'uso
  restano quelli del sito, gestiti dal sito;
- sopra ci mette uno stile (colori, caratteri, spazi di Lollos) e nasconde intestazione, piè di pagina e
  sfondi, come farebbe un'estensione del browser. Se il sito cambia, si perde solo il ritocco grafico;
- quando l'utente apre il selettore dei file, propone direttamente lo zip appena creato;
- quando nella pagina compare il link del trasferimento lo scrive su stdout (una riga JSON) e si chiude.
Cookie e accettazione delle condizioni restano salvati sul Mac, così la volta dopo non vengono richiesti.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import threading
from pathlib import Path

import webview

from . import config

SITE = "https://www.swisstransfer.com/it"
ASSETS = Path(__file__).with_name("swiss")
STORAGE = config.DATA_DIR / "swisstransfer"


def emit(**msg) -> None:
    print(json.dumps(msg, ensure_ascii=False), flush=True)


def _inject(window, css: str, js: str, on_found) -> None:
    """Stile e script entrano con i meccanismi di WebKit (WKUserScript, evaluateJavaScript), come in
    un'estensione del browser: non passano dalla pagina, quindi non toccano le sue regole di sicurezza."""
    import WebKit
    from PyObjCTools import AppHelper
    from webview.platforms import cocoa

    view = cocoa.BrowserView.instances[window.uid].webview
    logo = config.WEB_DIR / "img" / "logo-512.png"  # il logo di Lollos, al posto dell'illustrazione del sito
    logo_uri = "data:image/png;base64," + base64.b64encode(logo.read_bytes()).decode() if logo.exists() else ""
    source = f"(() => {{ const s = document.createElement('style'); s.id = 'lollos-theme'; s.textContent = {json.dumps(css)};"\
             f" (document.head || document.documentElement).append(s); window.__lollosLogo = {json.dumps(logo_uri)}; }})();\n{js}"

    def install():
        script = WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
            source, WebKit.WKUserScriptInjectionTimeAtDocumentEnd, True)
        view.configuration().userContentController().addUserScript_(script)  # per i caricamenti futuri
        view.evaluateJavaScript_completionHandler_(source, None)              # per la pagina già aperta
    AppHelper.callAfter(install)
    if os.environ.get("LOLLOS_SWISS_SNAPSHOT"):
        _snapshots(view, Path(os.environ["LOLLOS_SWISS_SNAPSHOT"]))
    if os.environ.get("LOLLOS_SWISS_FAKE_LINK"):  # solo per le prove: simula il link comparso nella pagina
        fake = json.dumps({"link": os.environ["LOLLOS_SWISS_FAKE_LINK"], "expires": "17/12/2026"})
        threading.Timer(6, lambda: AppHelper.callAfter(view.evaluateJavaScript_completionHandler_, f"window.__lollosFound = {fake}", None)).start()

    # lo script segna il link in window.__lollosFound: lo leggo spesso (lettura minuscola, non pesa sulla pagina)
    def poll():
        def got(result, error):
            if result:
                try:
                    on_found(json.loads(result))
                    return
                except ValueError:
                    pass
            threading.Timer(0.12, poll).start()
        AppHelper.callAfter(view.evaluateJavaScript_completionHandler_,
                            "window.__lollosFound ? JSON.stringify(window.__lollosFound) : ''", got)
    poll()


def _patch_file_picker(zip_path: Path) -> None:
    """La prima volta che la pagina chiede un file, rispondo con lo zip senza aprire il Finder."""
    from webview.platforms import cocoa

    original = cocoa.BrowserView.create_file_dialog
    state = {"used": False}

    def create_file_dialog(self, dialog_type, directory, allow_multiple, save_filename, file_filter, main_thread=False):
        if not state["used"] and zip_path.exists():
            state["used"] = True
            return [str(zip_path)]
        return original(self, dialog_type, str(zip_path.parent), allow_multiple, save_filename, file_filter, main_thread)

    cocoa.BrowserView.create_file_dialog = create_file_dialog


def _fade_out(window, seconds: float = 0.25) -> None:
    """Chiude la finestra con una dissolvenza breve (Core Animation), poi la distrugge."""
    from PyObjCTools import AppHelper

    def run():
        import AppKit
        nswin = window.native
        AppKit.NSAnimationContext.beginGrouping()
        ctx = AppKit.NSAnimationContext.currentContext()
        ctx.setDuration_(seconds)
        ctx.setTimingFunction_(Quartz.CAMediaTimingFunction.functionWithName_(Quartz.kCAMediaTimingFunctionEaseIn))
        nswin.animator().setAlphaValue_(0.0)
        AppKit.NSAnimationContext.endGrouping()
    import Quartz
    AppHelper.callAfter(run)
    threading.Timer(seconds + 0.05, window.destroy).start()


def _snapshots(view, out: Path) -> None:
    """Solo per lo sviluppo: salva ogni 2 secondi un'immagine del contenuto della finestra."""
    import AppKit
    from PyObjCTools import AppHelper

    def save(image, error):
        if image is not None:
            rep = AppKit.NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
            rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, None).writeToFile_atomically_(str(out), True)
        threading.Timer(2, tick).start()

    def tick():
        AppHelper.callAfter(view.takeSnapshotWithConfiguration_completionHandler_, None, save)
    tick()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--count", type=int, default=0)
    a = ap.parse_args()
    zip_path = Path(a.zip)

    css = (ASSETS / "theme.css").read_text(encoding="utf-8")
    js = (ASSETS / "bridge.js").read_text(encoding="utf-8")
    window = webview.create_window(
        "Invia con SwissTransfer — swisstransfer.com", SITE,
        width=760, height=840, min_size=(560, 640), background_color="#F4F5F8", text_select=True)
    state = {"injected": False, "done": False}

    def found(msg: dict) -> None:
        if state["done"]:
            return
        state["done"] = True
        emit(event="link", link=msg.get("link"), expires=msg.get("expires"))
        (threading.Timer(float(os.environ["LOLLOS_SWISS_HOLD"]), lambda: _fade_out(window)).start() if os.environ.get("LOLLOS_SWISS_HOLD") else _fade_out(window))  # il resto lo mostra Lollos, con il logo; HOLD solo per le prove

    def on_loaded():
        if state["injected"]:
            return
        state["injected"] = True
        try:
            _inject(window, css, js, found)
        except Exception as e:  # noqa: BLE001
            emit(event="warning", message=str(e))

    window.events.loaded += on_loaded
    window.events.closed += lambda: emit(event="closed")
    _patch_file_picker(zip_path)
    STORAGE.mkdir(parents=True, exist_ok=True)
    emit(event="open")
    webview.start(private_mode=False, storage_path=str(STORAGE))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        emit(event="error", message=str(e))
        sys.exit(1)
