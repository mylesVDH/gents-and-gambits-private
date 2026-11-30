"""What the auto-updater finds (GitHub's answers faked, nothing downloaded).

    python tools/updatertest.py

There is one edition, the full one, released on the private repo:
- it only ever looks there (never at the old public page);
- a newer release there is an update, the same or an older one is not;
- without access it says so (and offers the release page) instead of falling back to anything else;
- the read-only key built into the exe is used first, so no GitHub login is needed.
"""
import io
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import game.updater as U  # noqa: E402

OLD_PUBLIC = "mylesVDH/gents-and-gambits"


def fake_github(releases, asked):
    """releases: repo -> tag, or None for 'no access' (a private repo answers 404)."""
    def urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        repo = url.split("/repos/")[1].split("/releases")[0]
        asked.append(repo)
        tag = releases.get(repo)
        if tag is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        body = json.dumps({"tag_name": tag, "body": "", "assets": [
            {"name": "GentsAndGambits.exe", "url": f"https://api.github.com/repos/{repo}/releases/assets/1"}]})
        return io.BytesIO(body.encode())
    return urlopen


def run(token, releases, version="0.16"):
    asked = []
    U.EDITION = "full"
    U.VERSION = version
    U._token = lambda: token
    U.urllib.request.urlopen = fake_github(releases, asked)
    up = U.Updater()
    up._check()
    return up.state, getattr(up, "source", None), asked


def main():
    priv = U.PRIVATE_REPO
    ok = True
    # the key built into the exe is used first, without asking for a GitHub login
    orig_ed, orig_tok, called = U._edition, U._token, []
    U._edition = lambda: {"edition": "full", "repo": priv, "key": "built-in-key"}
    U.subprocess.run = lambda *a, **k: called.append(a) or (_ for _ in ()).throw(OSError("no gh"))
    key_ok = U._token() == "built-in-key" and not called
    U._edition = lambda: {}
    nokey_ok = U._token() in (None, os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_TOKEN"))
    U._edition = orig_ed
    print(f"  {'OK  ' if key_ok and nokey_ok else 'FAIL'} the built-in key is used, no GitHub login needed")
    ok &= key_ok and nokey_ok

    good = U.REPO == priv and not hasattr(U, "PUBLIC_REPO")
    print(f"  {'OK  ' if good else 'FAIL'} the updater only knows the private repo: {U.REPO}")
    ok &= good

    cases = [
        ("newer release -> update", "tok", {priv: "v0.17", OLD_PUBLIC: "v0.18"}, ("available", priv)),
        ("same version -> up to date", "tok", {priv: "v0.16", OLD_PUBLIC: "v0.18"}, ("uptodate", priv)),
        ("older release -> up to date", "tok", {priv: "v0.15"}, ("uptodate", priv)),
        ("no access -> says so, no fallback", None, {priv: None, OLD_PUBLIC: "v0.18"}, ("noaccess", priv)),
    ]
    for name, tok, rel, want in cases:
        state, source, asked = run(tok, rel)
        good = (state, source) == want and set(asked) == {priv}
        ok &= good
        print(f"  {'OK  ' if good else 'FAIL'} {name}: {state} from {source}, asked {asked}")
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
