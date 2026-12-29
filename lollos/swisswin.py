"""Finestra "Invia con SwissTransfer": il sito vero di SwissTransfer in una finestra di Lollos Foto.

Si avvia come processo separato (le finestre native vogliono il thread principale):
    python -m lollos.swisswin --zip <percorso> --name <nome> --count <n>
    python -m lollos.swisswin --prova [--immagini <cartella>]    (controllo automatico, vedi swissprova.py)

Cosa fa, e cosa no:
- carica https://www.swisstransfer.com così com'è, nella lingua dell'app: controlli anti-bot, codice via email e condizioni d'uso
  restano quelli del sito, gestiti dal sito;
- non ne cambia l'aspetto. Chi vuole può aggiungere un ritocco suo, come con un'estensione del browser: i file
  theme.css e theme.js in DATA_DIR/swiss, se ci sono, si caricano sopra la pagina;
- aggiunge da sola al modulo lo zip appena creato; se non ci riesce, lo propone quando l'utente sceglie i file.
  L'invio parte solo quando l'utente preme "Trasferisci";
- quando nella pagina compare il link del trasferimento lo scrive su stdout (una riga JSON) e si chiude.
Cookie e accettazione delle condizioni restano salvati sul Mac, così la volta dopo non vengono richiesti.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import unicodedata
from pathlib import Path

import webview

from . import config, i18n
from .i18n import t

SITE = "https://www.swisstransfer.com/"   # seguito dalla lingua dell'app
ASSETS = Path(__file__).with_name("swiss")
STORAGE = config.DATA_DIR / "swisstransfer"
PERSONAL = config.DATA_DIR / "swiss"   # ritocco personale, facoltativo


def emit(**msg) -> None:
    print(json.dumps(msg, ensure_ascii=False), flush=True)


def webkit_view(window):
    """La WKWebView della finestra (per gli script nativi e le istantanee)."""
    from webview.platforms import cocoa
    return cocoa.BrowserView.instances[window.uid].webview


def _inject(window, on_found) -> None:
    """Gli script entrano con i meccanismi di WebKit (WKUserScript, evaluateJavaScript), come in
    un'estensione del browser: non passano dalla pagina, quindi non toccano le sue regole di sicurezza.
    on_found riceve {"link", "expires"} quando lo script trova il link nella pagina."""
    import WebKit
    from PyObjCTools import AppHelper

    source = (ASSETS / "bridge.js").read_text(encoding="utf-8")
    css, extra = PERSONAL / "theme.css", PERSONAL / "theme.js"
    if css.exists():
        source += "\n(() => { if (document.getElementById('lollos-theme')) return; const s = document.createElement('style');"\
                  f" s.id = 'lollos-theme'; s.textContent = {json.dumps(css.read_text(encoding='utf-8'))};"\
                  " (document.head || document.documentElement).append(s); })();"
    if extra.exists():
        source += "\n" + extra.read_text(encoding="utf-8")
    view = webkit_view(window)
    logo = config.WEB_DIR / "img" / "logo-512.png"

    def install():
        import AppKit
        if logo.exists():  # nel Dock il logo di Lollos, non quello di Python
            AppKit.NSApp.setApplicationIconImage_(AppKit.NSImage.alloc().initWithContentsOfFile_(str(logo)))
        script = WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
            source, WebKit.WKUserScriptInjectionTimeAtDocumentEnd, True)
        view.configuration().userContentController().addUserScript_(script)  # per i caricamenti futuri
        view.evaluateJavaScript_completionHandler_(source, None)              # per la pagina già aperta
    AppHelper.callAfter(install)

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


def _patch_file_picker(zip_path: Path) -> dict:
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
    return state


def add_zip(window, zip_path: Path, picker: dict, on_result=None) -> None:
    """Aggiunge lo zip al modulo da sola, usando il campo dei file del sito (mai quello delle cartelle).

    Non passa dal pulsante "+": il sito a volte apre subito la scelta dei file, a volte un menu. Riprovo qualche
    volta, perché appena caricata la pagina può non essere ancora pronta; se non va, resta il "+" a mano."""
    from PyObjCTools import AppHelper
    name = json.dumps(unicodedata.normalize("NFC", zip_path.name))
    view = webkit_view(window)

    def js(code: str):
        box, ev = {}, threading.Event()

        def got(result, error):  # deve restituire None, altrimenti WebKit chiude il programma
            box["r"] = result
            ev.set()
        AppHelper.callAfter(view.evaluateJavaScript_completionHandler_, code, got)
        ev.wait(5)
        return box.get("r")

    def there(seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if js(f"(document.querySelector('main')?.textContent || '').normalize('NFC').includes({name})"):
                return True
            time.sleep(0.15)
        return False

    def run():
        ok = False
        for _ in range(6):
            picker["used"] = False
            if js("(() => { const i = document.querySelector('main form input[type=file]:not([webkitdirectory])');"
                  " if (!i) return false; i.value = ''; i.click(); return true; })()"):
                ok = there(1.5)
            else:
                time.sleep(0.5)
            if ok:
                break
        if not ok:
            picker["used"] = False
            emit(event="warning", message=t("zip non aggiunto da solo"))
        if on_result:
            on_result(ok)
    threading.Thread(target=run, daemon=True).start()


def _fade_out(window, seconds: float = 0.25) -> None:
    """Chiude la finestra con una dissolvenza breve (Core Animation), poi la distrugge."""
    from PyObjCTools import AppHelper

    def run():
        import AppKit
        import Quartz
        AppKit.NSAnimationContext.beginGrouping()
        ctx = AppKit.NSAnimationContext.currentContext()
        ctx.setDuration_(seconds)
        ctx.setTimingFunction_(Quartz.CAMediaTimingFunction.functionWithName_(Quartz.kCAMediaTimingFunctionEaseIn))
        window.native.animator().setAlphaValue_(0.0)
        AppKit.NSAnimationContext.endGrouping()
    AppHelper.callAfter(run)
    threading.Timer(seconds + 0.05, window.destroy).start()


def open_site(title: str, on_found, on_ready=None):
    """Crea la finestra sul sito e, al primo caricamento, inietta gli script. Va seguita da start()."""
    window = webview.create_window(title, SITE + i18n.lang(), width=760, height=840, min_size=(560, 640),
                                   background_color="#F4F5F8", text_select=True)
    state = {"injected": False}

    def on_loaded():
        if state["injected"]:
            return
        state["injected"] = True
        try:
            _inject(window, on_found)
        except Exception as e:  # noqa: BLE001
            emit(event="warning", message=str(e))
            return
        if on_ready:
            on_ready()

    window.events.loaded += on_loaded
    return window


def start() -> None:
    STORAGE.mkdir(parents=True, exist_ok=True)
    webview.start(private_mode=False, storage_path=str(STORAGE))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip")
    ap.add_argument("--name", default="")
    ap.add_argument("--count", type=int, default=0)
    ap.add_argument("--prova", action="store_true", help="controlla che la finestra funzioni ancora con il sito di oggi")
    ap.add_argument("--immagini", help="con --prova: cartella dove salvare un'immagine per ogni passo")
    a = ap.parse_args()
    if a.prova:
        from . import swissprova
        sys.exit(swissprova.run(Path(a.immagini) if a.immagini else None))
    if not a.zip:
        ap.error("serve --zip")
    zip_path = Path(a.zip)
    done = {"link": False}

    def found(msg: dict) -> None:
        if done["link"]:
            return
        done["link"] = True
        emit(event="link", link=msg.get("link"), expires=msg.get("expires"))
        _fade_out(window)  # il resto lo mostra Lollos, con il logo

    picker = _patch_file_picker(zip_path)
    window = open_site(t("Invia con SwissTransfer") + " — swisstransfer.com", found, lambda: add_zip(window, zip_path, picker))
    window.events.closed += lambda: emit(event="closed")
    emit(event="open")
    start()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        emit(event="error", message=str(e))
        sys.exit(1)
