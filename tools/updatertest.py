"""Which build the auto-updater installs (GitHub's answers faked, nothing downloaded).

    python tools/updatertest.py

- a PC that can see the private repo gets the FULL edition, even when it runs the public build now;
- a full-edition exe never swaps itself for the public build (not even a newer one);
- everyone else gets the public build, as before.
"""
import io
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import game.updater as U  # noqa: E402


def fake_github(releases):
    """releases: repo -> tag, or None for 'no access' (a private repo answers 404)."""
    def urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        repo = url.split("/repos/")[1].split("/releases")[0]
        tag = releases.get(repo)
        if tag is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        body = json.dumps({"tag_name": tag, "body": "", "assets": [
            {"name": "GentsAndGambits.exe", "url": f"https://api.github.com/repos/{repo}/releases/assets/1"}]})
        return io.BytesIO(body.encode())
    return urlopen


def run(edition, token, releases, version="0.15"):
    U.EDITION = edition
    U.VERSION = version
    U._token = lambda: token
    U.urllib.request.urlopen = fake_github(releases)
    up = U.Updater()
    up._check()
    return up.state, getattr(up, "source", None)


def main():
    pub, priv = U.PUBLIC_REPO, U.PRIVATE_REPO
    cases = [
        ("public exe, private access, same version -> switch to full", "public", "tok", {pub: "v0.15", priv: "v0.15"},
         ("available", priv)),
        ("public exe, private access, newer full -> full", "public", "tok", {pub: "v0.15", priv: "v0.16"},
         ("available", priv)),
        ("public exe, no login -> public as before", "public", None, {pub: "v0.16", priv: "v0.16"},
         ("available", pub)),
        ("public exe, login without access -> public", "public", "tok", {pub: "v0.16", priv: None},
         ("available", pub)),
        ("full exe, public newer, full not yet -> stay full", "full", "tok", {pub: "v0.16", priv: "v0.15"},
         ("uptodate", priv)),
        ("full exe, newer full -> full", "full", "tok", {pub: "v0.16", priv: "v0.16"}, ("available", priv)),
        ("full exe, no access -> never the public build", "full", None, {pub: "v0.16", priv: None},
         ("noaccess", priv)),
    ]
    ok = True
    # the key built into the full exe is used first, without asking for a GitHub login
    orig_ed, orig_tok, called = U._edition, U._token, []
    U._token = orig_tok
    U._edition = lambda: {"edition": "full", "repo": priv, "key": "built-in-key"}
    U.subprocess.run = lambda *a, **k: called.append(a) or (_ for _ in ()).throw(OSError("no gh"))
    key_ok = U._token() == "built-in-key" and not called
    U._edition = lambda: {}
    nokey_ok = U._token() in (None, os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_TOKEN"))
    U._edition = orig_ed
    print(f"  {'OK  ' if key_ok and nokey_ok else 'FAIL'} the full exe's built-in key is used, no GitHub login needed")
    ok &= key_ok and nokey_ok
    for name, ed, tok, rel, want in cases:
        got = run(ed, tok, rel)
        good = got == want
        ok &= good
        print(f"  {'OK  ' if good else 'FAIL'} {name}: {got}")
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
