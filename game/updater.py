"""Updates from the game's GitHub page (github.com/mylesVDH/gents-and-gambits).

    check()     asks GitHub for the latest release (in the background) and compares its tag (v0.10) with VERSION
    download()  fetches GentsAndGambits.exe from that release next to the running exe (as .new)
    install()   swaps it in (the running exe is renamed to .old, which is allowed on Windows) and restarts

The repo is public, so no login is needed. A GitHub login on the computer (GH_TOKEN / GITHUB_TOKEN, or the GitHub
CLI's `gh auth token`) is used when there is one (it would also reach a private repo); if GitHub can't be reached
the game offers to open the download page in the browser.
"""
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request

from .settings import FROZEN, ROOT
from .changelog import UPDATES

PUBLIC_REPO = "mylesVDH/gents-and-gambits"
PRIVATE_REPO = "mylesVDH/gents-and-gambits-private"  # source + every file; the full edition's releases


def _edition():
    """Which build this is: the exe carries assets/edition.json (public: the public page; full: the private repo)."""
    try:
        with open(os.path.join(ROOT, "assets", "edition.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


EDITION = _edition().get("edition", "public" if FROZEN else "source")
REPO = _edition().get("repo", PUBLIC_REPO)
PAGE = f"https://github.com/{REPO}/releases/latest"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
EXE_NAME = "GentsAndGambits.exe"
VERSION = UPDATES[0]["version"]
AGENT = f"GentsAndGambits-updater/{VERSION}"


def vtuple(v):
    """'v0.10' -> (0, 10); anything odd sorts as (0,)."""
    parts = []
    for p in str(v).lstrip("vV").split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(num) if num else 0)
    return tuple(parts) or (0,)


def newer(tag, current=None):
    return vtuple(tag) > vtuple(current if current is not None else VERSION)


def _api(repo):
    return f"https://api.github.com/repos/{repo}/releases/latest"


def _page(repo):
    return f"https://github.com/{repo}/releases/latest"


def _sources(token):
    """Where to look for updates, best first. The full edition (private repo) whenever this PC can see it, so a public
    build on a PC with access becomes the full edition; a full build only ever looks there (it must never swap itself
    for the public build, which has stand-ins instead of the private files); everyone else gets the public page."""
    if EDITION == "full":
        return [PRIVATE_REPO]
    return ([PRIVATE_REPO] if token else []) + [PUBLIC_REPO]


def _token():
    """A key for the private repo: the one built into the full exe (read-only, so updates work on every PC), else a
    GitHub login on this computer, if there is one (never shown or stored)."""
    key = _edition().get("key")
    if key:
        return key
    for k in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(k):
            return os.environ[k].strip()
    try:
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no console flash from the exe
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=4, creationflags=flags)
        tok = out.stdout.strip()
        return tok if out.returncode == 0 and tok else None
    except (OSError, subprocess.SubprocessError):
        return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _request(url, token=None, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": accept,
                                               "X-GitHub-Api-Version": "2022-11-28"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    return req


def exe_path():
    return os.path.abspath(sys.executable) if FROZEN else None


def cleanup_old():
    """After an update: remove the previous exe that install() renamed to .old."""
    p = exe_path()
    if p and os.path.exists(p + ".old"):
        try:
            os.remove(p + ".old")
        except OSError:
            pass


class Updater:
    """state: idle | checking | uptodate | available | downloading | ready | noaccess | error"""

    def __init__(self):
        self.state = "idle"
        self.latest = None       # tag of the newest release
        self.notes = ""
        self.asset_url = None
        self.progress = 0.0
        self.error = ""
        self._token = None
        self.source = None       # the repo the latest release came from (PRIVATE_REPO = the full edition)
        self.auto = False        # download + install by itself once found (the auto-updater)

    # ---------------------------------------------------------------- checking
    def check(self, auto=False):
        if self.state in ("checking", "downloading"):
            return
        self.auto = auto
        self.state, self.error = "checking", ""
        threading.Thread(target=self._check, daemon=True).start()

    def _check(self):
        try:
            self._token = _token()
            repos = _sources(self._token)
            for i, repo in enumerate(repos):
                self.source = repo
                try:
                    with urllib.request.urlopen(_request(_api(repo), self._token), timeout=10) as r:
                        data = json.loads(r.read().decode("utf-8"))
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (401, 403, 404) and i < len(repos) - 1:
                        continue  # a login without access to the private repo: the public page
                    raise
            self.latest = data.get("tag_name", "")
            self.notes = data.get("body") or ""
            self.asset_url = next((a.get("url") for a in data.get("assets", [])
                                   if a.get("name", "").lower() == EXE_NAME.lower()), None)
            # the full edition of the same version counts as an update for a public build (it has the real files)
            to_full = self.source == PRIVATE_REPO and EDITION != "full" and vtuple(self.latest) >= vtuple(VERSION)
            self.state = "available" if newer(self.latest) or to_full else "uptodate"
            if self.state == "available" and self.auto and self.can_install():
                self.download()
        except urllib.error.HTTPError as e:
            # a private repo answers 404 to anyone without access
            self.state = "noaccess" if e.code in (401, 403, 404) else "error"
            self.error = f"GitHub said {e.code}"
        except Exception as e:  # offline, DNS, timeout...
            self.state, self.error = "error", type(e).__name__

    def can_install(self):
        """Only the exe can replace itself (from source: just pull / run the new code)."""
        return FROZEN and self.asset_url is not None

    # ---------------------------------------------------------------- downloading
    def download(self):
        if not self.can_install() or self.state == "downloading":
            return
        self.state, self.progress = "downloading", 0.0
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self):
        target = exe_path() + ".new"
        try:
            # the asset API answers with a redirect to a signed download link, which must not get the token
            opener = urllib.request.build_opener(_NoRedirect)
            req = _request(self.asset_url, self._token, "application/octet-stream")
            try:
                r = opener.open(req, timeout=20)
                url, first = None, r
            except urllib.error.HTTPError as e:
                if e.code not in (301, 302, 303, 307, 308):
                    raise
                url, first = e.headers.get("Location"), None
            r = first or urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=20)
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(target, "wb") as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    self.progress = done / total if total else 0.0
            r.close()
            if done < 1_000_000:  # an exe is tens of MB; anything tiny is an error page
                raise ValueError("download too small")
            self.state = "ready"
        except Exception as e:
            self.state, self.error = "error", type(e).__name__
            try:
                os.remove(target)
            except OSError:
                pass

    # ---------------------------------------------------------------- installing
    def install(self, app):
        """Swap the new exe in and start it; this copy quits."""
        if self.state != "ready":
            return False
        p = exe_path()
        try:
            if os.path.exists(p + ".old"):
                os.remove(p + ".old")
            os.replace(p, p + ".old")      # Windows lets a running exe be renamed...
            os.replace(p + ".new", p)      # ...so the new one can take its place
        except OSError as e:
            self.state, self.error = "error", type(e).__name__
            return False
        try:
            subprocess.Popen([p], cwd=os.path.dirname(p), close_fds=True)
        except OSError:
            pass
        app.meta.save()
        app.quit()
        return True

    # ---------------------------------------------------------------- text for the menus
    def status(self):
        s = self.state
        if s == "idle":
            return f"Version {VERSION}"
        if s == "checking":
            return "Checking for updates..."
        if s == "uptodate":
            return f"Version {VERSION} is the newest."
        if s == "available":
            if not FROZEN:
                return f"{self.latest} is out (you are running the source, {VERSION})."
            if self.can_install():
                return f"{self.latest} is out (you have {VERSION})."
            return f"{self.latest} is out: download it from the page."
        if s == "downloading":
            return f"Downloading {self.latest}... {int(self.progress * 100)}%"
        if s == "ready":
            return f"{self.latest} is downloaded. Restart to update."
        if s == "noaccess":
            return "Can't see the releases without a GitHub login. Open the page to check."
        return f"Couldn't check for updates ({self.error})."


UPDATER = Updater()


def open_page():
    import webbrowser
    webbrowser.open(_page(UPDATER.source) if UPDATER.source else PAGE)
