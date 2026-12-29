"""Prova automatica della finestra di SwissTransfer:  python -m lollos.swisswin --prova [--immagini DIR]

Il ritocco grafico (swiss/theme.css) e il riconoscimento del link (swiss/bridge.js) dipendono da com'è fatto
il sito, che può cambiare senza preavviso. Questa prova apre la finestra vera e controlla, in circa 15 secondi:

1. sul sito vero: c'è ancora il modulo di invio con il campo dei file, i colori di Lollos prendono effetto e uno
   zip di prova si aggiunge da solo al modulo (senza premere "Trasferisci": non parte);
2. sulla ricostruzione della schermata di caricamento (swiss/prove/avanzamento.js): compare la barra di
   Lollos, si muove, e il riquadro animato del sito è nascosto;
3. sulla ricostruzione della pagina finale (swiss/prove/pagina-finale.js): il link e la scadenza vengono
   letti, c'è il logo di Lollos, e illustrazione, "Copia il link", "Nuovo trasferimento?" e QR sono nascosti.

Non carica nulla e non invia nulla. Esce con 0 se tutto va, 1 altrimenti, e scrive cosa non va.
Le ricostruzioni vanno aggiornate se il sito cambia struttura (insieme a bridge.js).
"""
from __future__ import annotations

import json
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from . import swisswin

PROVE = swisswin.ASSETS / "prove"
FAKE_LINK = "https://www.swisstransfer.com/dl/01a1eaa2-8486-73c4-a0d0-b01058512345"  # quello delle ricostruzioni

# Controlli scritti come espressioni JS che restituiscono {nome: vero/falso}. "Nascosto" vuol dire davvero non
# disegnato (nessun riquadro sullo schermo), non solo marcato con una classe: così si accorge anche di uno stile rotto.
VISIBLE = "const visible = (el) => !!el && el.getClientRects().length > 0;"
SITE_CHECK = """JSON.stringify((() => {
  const brand = "rgb(75, 95, 224)";
  const form = document.querySelector("#app main form");
  return {
    "il modulo di invio c'è (#app main form)": !!form,
    "ha il campo dei file (input[type=file])": !!form?.querySelector("input[type=file]"),
    "lo stile di Lollos è caricato": !!document.getElementById("lollos-theme") && document.documentElement.classList.contains("lollos"),
    "lo sfondo è quello di Lollos": getComputedStyle(document.body).backgroundColor === "rgb(244, 245, 248)",
    "i colori del sito (--esds-*) prendono quelli di Lollos": [...document.querySelectorAll("#app main button, #app main a")]
      .some((b) => [getComputedStyle(b).backgroundColor, getComputedStyle(b).color].includes(brand)),
  };
})())"""

PROGRESS_CHECK = """JSON.stringify((() => { """ + VISIBLE + """
  const bar = document.querySelector(".lollos-progress");
  const w = parseFloat(bar?.querySelector(".lollos-bar i")?.style.width || "0");
  const anim = [...document.querySelectorAll("main div")].find((d) => d.style.width === "170px");
  return {
    "compare la barra di Lollos": visible(bar),
    "la barra avanza": w > 14,
    "il testo dice «Caricamento … di …»": /^Caricamento \\d+% · [\\d,]+ MB di [\\d,]+ MB$/.test(bar?.querySelector("p")?.textContent || ""),
    "il riquadro animato del sito è nascosto": !!anim && !visible(anim),
    "«Annulla» resta, con lo stile di Lollos": visible(document.querySelector("button.lollos-cancel")),
  };
})())"""

FORM_CHECK = """JSON.stringify((() => { """ + VISIBLE + """
  const form = document.querySelector("#app main form");
  const field = (n) => form.querySelector(`[aria-label^="${n}"]`);
  const go = form.querySelector("button[type=submit]");
  return {
    "«Trasferisci» c'è, con il colore di Lollos": visible(go) && getComputedStyle(go).backgroundColor === "rgb(75, 95, 224)",
    "«Link» è già scelto": /Link/.test(form.querySelector("button[aria-pressed=true]")?.textContent || ""),
    "il campo per la propria e-mail si vede": visible(field("Il tuo indirizzo e-mail")),
    "titolo e messaggio facoltativi sono nascosti": !visible(field("Titolo")) && !visible(field("Messaggio")),
  };
})())"""

FINAL_CHECK = """JSON.stringify((() => { """ + VISIBLE + """
  const hidden = (el) => !!el && !visible(el);
  const logo = document.querySelector(".lollos-logo");
  const copy = [...document.querySelectorAll("main button")].find((b) => /Copia il link/.test(b.textContent));
  const next = [...document.querySelectorAll("main a")].find((a) => /Nuovo trasferimento/.test(a.textContent));
  const qr = document.querySelector("img[alt*='QR']");
  const art = document.querySelector("main svg[width='170']");
  return {
    "il logo di Lollos c'è ed è caricato": visible(logo) && logo.naturalWidth > 0,
    "il logo sta sopra il titolo": !!logo && logo.nextElementSibling?.tagName === "H1",
    "l'illustrazione del sito è nascosta": hidden(art),
    "«Copia il link» è nascosto": hidden(copy),
    "«Nuovo trasferimento?» è nascosto": hidden(next),
    "il riquadro dell'app con il QR è nascosto": hidden(qr),
    "il link resta visibile": visible(document.querySelector("p.truncate")),
  };
})())"""


class _Runner:
    def __init__(self, window, shots: Path | None, sample: Path, picker: dict) -> None:
        self.window = window
        self.zip = sample
        self.picker = picker
        self.shots = shots
        self.found: dict | None = None
        self.ok = True
        self.ready = threading.Event()

    def js(self, expr: str, timeout: float = 10):
        from PyObjCTools import AppHelper
        box, ev = {}, threading.Event()

        def got(result, error):
            box["r"], box["e"] = result, error
            ev.set()
        AppHelper.callAfter(swisswin.webkit_view(self.window).evaluateJavaScript_completionHandler_, expr, got)
        if not ev.wait(timeout):
            raise TimeoutError("la pagina non risponde")
        if box["e"] is not None:
            raise RuntimeError(str(box["e"].localizedDescription() if hasattr(box["e"], "localizedDescription") else box["e"]))
        return box["r"]

    def wait_for(self, expr: str, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.js(expr):
                return True
            time.sleep(0.3)
        return False

    def report(self, title: str, checks: dict) -> None:
        print(f"\n{title}")
        for name, passed in checks.items():
            print(f"  {'✓' if passed else '✗'} {name}")
            self.ok &= bool(passed)

    def snapshot(self, name: str) -> None:
        if not self.shots:
            return
        import AppKit
        from PyObjCTools import AppHelper
        self.shots.mkdir(parents=True, exist_ok=True)
        ev = threading.Event()

        def save(image, error):
            if image is not None:
                rep = AppKit.NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
                rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, None).writeToFile_atomically_(
                    str(self.shots / f"{name}.png"), True)
            ev.set()
        AppHelper.callAfter(swisswin.webkit_view(self.window).takeSnapshotWithConfiguration_completionHandler_, None, save)
        ev.wait(5)

    def steps(self) -> None:
        try:
            if not self.ready.wait(30):
                self.report("1. Sito vero", {"la pagina di SwissTransfer si carica (rete?)": False})
                return
            loaded = self.wait_for("!!document.querySelector('#app main form')", 20)
            time.sleep(1)  # le transizioni del sito
            self.report("1. Sito vero (swisstransfer.com)", json.loads(self.js(SITE_CHECK)) if loaded
                        else {"il modulo di invio compare entro 20 secondi": False})
            self.snapshot("1-modulo")

            # come nell'uso vero: lo zip (qui uno minuscolo) entra nel modulo da solo. Non parte niente: "Trasferisci" non si preme
            added, ev = [], threading.Event()
            swisswin.add_zip(self.window, self.zip, self.picker, lambda ok: (added.append(ok), ev.set()))
            ev.wait(15)
            time.sleep(0.6)
            self.report("   Zip nel modulo", {"lo zip viene aggiunto da solo": added == [True],
                                              **(json.loads(self.js(FORM_CHECK)) if added == [True] else {})})
            self.snapshot("1-zip-aggiunto")

            self.js((PROVE / "avanzamento.js").read_text(encoding="utf-8"))
            time.sleep(1.6)  # la barra si aggiorna ogni 400 ms, la ricostruzione sale del 4% ogni 400 ms
            self.report("2. Caricamento in corso (ricostruzione)", json.loads(self.js(PROGRESS_CHECK)))
            self.snapshot("2-caricamento")

            self.js((PROVE / "pagina-finale.js").read_text(encoding="utf-8"))
            end = time.monotonic() + 6
            while self.found is None and time.monotonic() < end:
                time.sleep(0.1)
            time.sleep(0.4)
            checks = {"il link viene letto": (self.found or {}).get("link") == FAKE_LINK,
                      "la scadenza viene letta («18 nov 2026»)": (self.found or {}).get("expires") == "18 nov 2026"}
            checks.update(json.loads(self.js(FINAL_CHECK)))
            self.report("3. Pagina finale (ricostruzione)", checks)
            self.snapshot("3-pagina-finale")
        except Exception as e:  # noqa: BLE001
            self.report("Errore durante la prova", {str(e): False})
        finally:
            print("\n" + ("Tutto a posto." if self.ok else "Qualcosa non va: il sito potrebbe essere cambiato."
                          " Le ricostruzioni sono in lollos/swiss/prove/."), flush=True)
            if self.shots:
                print(f"Immagini dei passi: {self.shots}")
            self.window.destroy()


def run(shots: Path | None = None) -> int:
    holder: dict = {}

    def found(msg: dict) -> None:
        holder["runner"].found = msg   # nella prova la finestra non si chiude da sola

    with tempfile.TemporaryDirectory() as tmp:
        sample = Path(tmp) / "Prova di Lollos – città.zip"  # accenti e trattini, come nei nomi veri
        with zipfile.ZipFile(sample, "w") as z:
            z.writestr("prova.txt", "prova")
        picker = swisswin._patch_file_picker(sample)
        window = swisswin.open_site("Prova — Invia con SwissTransfer", found, on_ready=lambda: holder["runner"].ready.set())
        runner = holder["runner"] = _Runner(window, shots, sample, picker)
        threading.Thread(target=runner.steps, daemon=True).start()
        print("Prova della finestra di SwissTransfer (non carica né invia nulla)…", flush=True)
        swisswin.start()
    return 0 if runner.ok else 1
