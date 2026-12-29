// Lingua dell'interfaccia: la decide il server (lollos/i18n.py), che la scrive in <html lang>.
// Nel codice i testi sono in italiano; in inglese si cercano in en.js. tests/test_lingue.py controlla che ci siano tutti.
import { EN } from "./en.js";

export const lang = document.documentElement.lang === "en" ? "en" : "it";
// formato di date e numeri: in inglese quello del Mac se è una variante dell'inglese (en-US, en-AU…)
export const locale = lang === "it" ? "it-IT" : navigator.languages.find((l) => l.startsWith("en-")) || "en-GB";

const find = (text) => (lang === "en" && EN[text]) || text;

/** Testo nella lingua dell'app; {nome} viene sostituito con il valore dato. */
export const tr = (text, values = {}) => find(text).replace(/\{(\w+)\}/g, (all, key) => values[key] ?? all);

/** Singolare o plurale. Nel dizionario le due forme stanno insieme: "elemento|elementi". */
export const plural = (n, one, many) => find(`${one}|${many}`).split("|")[n === 1 ? 0 : 1];
