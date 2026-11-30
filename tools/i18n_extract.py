"""Collect the game's text for translation.

    python tools/i18n_extract.py [capture.json ...]  ->  tools/i18n_catalog.json (+ a list of untranslated keys)

Sources: every string literal and f-string in game/*.py that looks like text a player could see (f-string fields
become {0}, {1}, ...; numbers become {n} like at runtime), plus runtime captures made with GG_I18N_CAPTURE=<file>.
"""
import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUM = re.compile(r"\d+(?:[.,]\d+)*")
SKIP_FILES = {"i18n.py", "settings.py", "net.py", "voice.py"}
ID = re.compile(r"^[a-z0-9_./\\:-]*$")          # ids, keys, file names
PATHY = re.compile(r"\.(png|ogg|wav|mp3|json|ttf|ttc|py)$|[/\\]")
FMT = re.compile(r"^[{}:.,%0-9a-z<>+\-#]*$")


FIELD_OR_NUM = re.compile(r"\{[^{}]*\}|\d+(?:[.,]\d+)*")


def norm_numbers(s):
    """Numbers and str.format fields ({v}, {:.1f}) both become {0}, {1}, ... in order."""
    i = [0]

    def sub(m):
        i[0] += 1
        return "{%d}" % (i[0] - 1)
    return FIELD_OR_NUM.sub(sub, s)


def looks_like_text(s):
    t = s.strip()
    if len(t) < 2 or not any(c.isalpha() for c in t):
        return False
    if ID.match(t) and " " not in t:
        return False
    if PATHY.search(t) and " " not in t:
        return False
    if FMT.match(t):
        return False
    if re.fullmatch(r"[NSWE]+", t):  # door sides ("NSWE")
        return False
    if t.endswith("~"):  # shot trail ids ("boomerang~")
        return False
    if t.startswith(("#", "rgba", "http", "%", "SDL_", "pygame")):
        return False
    if re.match(r"^[A-Z][a-z]+[A-Z]\w+$", t):  # CamelCase class / sprite names
        return False
    if re.match(r"^[A-Z][a-zA-Z]+/", t):
        return False
    if re.match(r"^[\w' \-&{}]+/[\w' \-&{}]+$", t) and not re.search(r"/s|\d/\d|\}/\{", t):  # sprite keys
        return False
    if "_" in t and re.match(r"^[\w.]+$", t):  # sound and asset names
        return False
    return True


class V(ast.NodeVisitor):
    def __init__(self):
        self.out = set()
        self.doc = set()

    def visit_Module(self, n):
        self._docs(n)
        self.generic_visit(n)

    def visit_FunctionDef(self, n):
        self._docs(n)
        self.generic_visit(n)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, n):
        self._docs(n)
        self.generic_visit(n)

    def _docs(self, n):
        for st in getattr(n, "body", []):
            if isinstance(st, ast.Expr) and isinstance(getattr(st, "value", None), ast.Constant):
                self.doc.add(id(st.value))

    def visit_Subscript(self, n):  # d["key"] lookups are never text
        self.visit(n.value)
        if not (isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str)):
            self.visit(n.slice)

    def visit_Call(self, n):
        f = n.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        # never text: dict keys asked for by .get / getattr / sound names / sprites / options
        if name in ("get", "getattr", "setattr", "hasattr", "play", "raw", "token", "startswith", "endswith", "split",
                    "join", "replace", "pop", "setdefault", "index", "count", "music", "loop", "stop", "load",
                    "open", "path", "environ", "strftime", "encode", "decode", "struct", "pack", "unpack", "send",
                    "fade", "portrait", "flash_sprite", "sprite", "isinstance", "format_exc"):
            self.visit(f)
            for a in n.args[1:] if name in ("getattr", "setattr", "hasattr") else []:
                self.visit(a)
            for k in n.keywords:
                self.visit(k.value)
            return
        self.generic_visit(n)

    def visit_Compare(self, n):  # x == "id" comparisons are never text
        self.visit(n.left)

    def visit_Constant(self, n):
        if isinstance(n.value, str) and id(n) not in self.doc and looks_like_text(n.value):
            self.out.add(norm_numbers(n.value))
            if " Special:" in n.value:  # character descriptions are shown in two parts
                head, tail = n.value.split(" Special:", 1)
                self.out.add(norm_numbers(head))
                self.out.add(norm_numbers(tail.split(" - ", 1)[-1].strip()))

    def visit_JoinedStr(self, n):
        parts, k, lit = [], 0, ""
        for v in n.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value).replace("{", "{{").replace("}", "}}"))
                lit += str(v.value)
            else:
                parts.append("\0%d\0" % k)
                k += 1
        if sum(c.isalpha() for c in lit) < 3:
            return
        if not looks_like_text(lit) and not (" " in lit and re.search(r"[A-Za-z]{2}", lit)):  # " got ", " Lv"
            return
        s = "".join(parts)
        # numbers in the literal parts first, then the fields after them
        s = s.replace("{{", "{").replace("}}", "}")
        fields = re.split(r"\0(\d+)\0", s)
        out, i = "", 0
        for j, piece in enumerate(fields):
            if j % 2 == 0:
                def sub(m):
                    nonlocal i
                    i += 1
                    return "{%d}" % (i - 1)
                out += NUM.sub(sub, piece)
            else:
                out += "{%d}" % i
                i += 1
        self.out.add(out)


def static_strings():
    found = set()
    gdir = os.path.join(ROOT, "game")
    for fn in sorted(os.listdir(gdir)):
        if not fn.endswith(".py") or fn in SKIP_FILES:
            continue
        tree = ast.parse(open(os.path.join(gdir, fn), encoding="utf-8").read())
        v = V()
        v.visit(tree)
        found |= v.out
    return found


def composite(k):
    """Runtime text the translator builds from other keys (a prefix + an item name, initials badges...)."""
    t = k.strip()
    if re.match(r"^[A-Z]{1,2}$", t):
        return True
    if t.startswith(("[E] ", "+ ")) and "{" not in t:
        return True
    if re.match(r"^(Bot|Player)", t) and (" got " in t or " revived " in t):
        return True
    return t in ("hello void", "hi", "x")


def main():
    keys = static_strings()
    for cap in sys.argv[1:]:
        try:
            keys |= {k for k in json.load(open(cap, encoding="utf-8")) if any(c.isalpha() for c in k)}
        except (OSError, ValueError):
            pass
    keys = sorted(k for k in keys if k.strip() and not composite(k))
    out = os.path.join(ROOT, "tools", "i18n_catalog.json")
    json.dump(keys, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    zh_path = os.path.join(ROOT, "game", "lang", "zh.json")
    zh = json.load(open(zh_path, encoding="utf-8")) if os.path.exists(zh_path) else {}
    missing = [k for k in keys if k not in zh]
    print(f"{len(keys)} strings, {len(missing)} without Chinese")
    json.dump(missing, open(os.path.join(ROOT, "tools", "i18n_missing.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
