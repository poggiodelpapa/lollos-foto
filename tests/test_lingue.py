"""I testi dell'app esistono in tutte e due le lingue: niente frasi rimaste in italiano, niente traduzioni inutili."""
import ast
import json
import re
import unittest
from pathlib import Path

from lollos import gazetteer, importer, vocab
from lollos.en import EN

ROOT = Path(__file__).resolve().parent.parent
HOLE = re.compile(r"\{\w+\}")


def python_texts() -> set[str]:
    """Primo argomento di ogni t("…") del server, più le tabelle tradotte al momento di mostrarle."""
    out = {kind for kind, _ in gazetteer.KINDS.values()} | {"località"}
    out |= {g["label"] for g in importer.ANDROID_GROUPS.values()} | {c["group"] for c in vocab.BY_KEY.values()}
    out |= {"Video", "Screenshot", "Preferiti"}   # tipi capiti dalla ricerca (query.KIND_WORDS)
    for path in (ROOT / "lollos").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            name = getattr(getattr(node, "func", None), "id", "") or getattr(getattr(node, "func", None), "attr", "")
            if isinstance(node, ast.Call) and name in ("t", "t_") and node.args and isinstance(node.args[0], ast.Constant):
                out.add(node.args[0].value)
    return out


def js_texts() -> set[str]:
    out = set()
    for path in (ROOT / "web/js").glob("*.js"):
        code = path.read_text("utf-8")
        out |= set(re.findall(r'\btr\("([^"]+)"', code))
        out |= {f"{one}|{many}" for one, many in re.findall(r'\bplural\([^"`]*?, "([^"]+)", "([^"]+)"\)', code)}
    return out


def js_dictionary() -> dict[str, str]:
    code = (ROOT / "web/js/en.js").read_text("utf-8")
    return json.loads(code[code.index("{"):code.rindex("}") + 1])


class Lingue(unittest.TestCase):
    def check(self, used: set[str], known: dict[str, str]) -> None:
        self.assertEqual(sorted(used - known.keys()), [], "testi senza traduzione")
        self.assertEqual(sorted(known.keys() - used), [], "traduzioni che nessuno usa più")
        for it, en in known.items():
            self.assertEqual(sorted(set(HOLE.findall(it))), sorted(set(HOLE.findall(en))), it)
            self.assertEqual(it.count("|"), en.count("|"), it)

    def test_server(self):
        self.check(python_texts(), EN)

    def test_interfaccia(self):
        self.check(js_texts(), js_dictionary())

    def test_categorie(self):
        for c in vocab.BY_KEY.values():
            self.assertTrue(c["label"]["en"] and c["words"]["en"] and "" not in c["words"]["en"], c["key"])


if __name__ == "__main__":
    unittest.main()
