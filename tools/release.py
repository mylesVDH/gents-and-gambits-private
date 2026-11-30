"""Publish a version of the game. The FULL edition (every file) on the private repo is the one that's maintained.

    python tools/release.py              build + self-test the FULL exe, publish it on the private repo
                                         (mylesVDH/gents-and-gambits-private, which also holds the source)
    python tools/release.py --public     the PUBLIC build (leaves out what is not ours to publish, stand-ins instead)
                                         on the public page (github.com/mylesVDH/gents-and-gambits)
    python tools/release.py --full       same as no flag (kept for old notes)

Updates on every PC: the full exe's updater reads the private repo, which needs a key. Set GG_UPDATE_TOKEN to a
fine-grained GitHub token with read-only "Contents" access to the private repo only, before building; the build
puts it in the exe (never in git), so the updater works without a GitHub login. Without it, the full exe can only
update on PCs that are signed in to GitHub with access to the repo.
    python tools/release.py --no-build   reuse dist/GentsAndGambits.exe
    python tools/release.py --dry-run    only write build/page/README.md, CHANGELOG.md and the release notes

The version and its notes come from game/changelog.py (the newest entry): bump the version there first. The page is
the repo's README (download link, how to install, what's new) plus CHANGELOG.md with every version; each release
carries the exe and that version's notes. The in-game updater (game/updater.py) reads the latest release.
Needs the GitHub CLI (`gh`) signed in to an account that owns the repo.
"""
import base64
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from game.changelog import UPDATES  # noqa: E402
from game.updater import PUBLIC_REPO, PRIVATE_REPO, EXE_NAME  # noqa: E402

FULL = "--public" not in sys.argv  # the full edition unless asked for the public one
REPO = PRIVATE_REPO if FULL else PUBLIC_REPO

PAGE_DIR = os.path.join(ROOT, "build", "page")


def gh(*args, check=True, input=None):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=input)
    if check and r.returncode != 0:
        raise SystemExit(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()}")
    return r


def notes_md(up):
    return "\n".join(f"- {n}" for n in up["notes"])


def release_notes(up):
    if FULL:
        return (f"## {up['title']} (full edition)\n\n{notes_md(up)}\n\n"
                f"**Full edition, private: every original file included. Don't share this exe outside the repo.**\n"
                f"It updates itself from this repo when the computer has a GitHub login (the GitHub CLI `gh`); "
                f"otherwise download new versions here.\n")
    return (f"## {up['title']}\n\n{notes_md(up)}\n\n"
            f"**Download `{EXE_NAME}` below.** Windows may warn that it is from an unknown publisher: "
            f"*More info* -> *Run anyway*. Already playing? The game updates itself (Settings > Game > Updates).\n")


def changelog_md():
    out = ["# Gents & Gambits: changelog", ""]
    for up in UPDATES:
        out += [f"## v{up['version']}: {up['title']} ({up['date']})", "", notes_md(up), ""]
    return "\n".join(out)


def readme_md():
    up = UPDATES[0]
    dl = f"https://github.com/{REPO}/releases/latest/download/{EXE_NAME}"
    return f"""# Gents & Gambits

A fast bullet-hell roguelite for 1-8 players (online co-op with voice chat), with six floors, a band of musical
gents, The Celestial and Ali Shalileh's final encounter.

## Download

**[Download {EXE_NAME} (v{up['version']})]({dl})**, or pick a version on the
[releases page](https://github.com/{REPO}/releases).

1. Download the exe and put it anywhere (a folder of its own is tidy).
2. Double-click it. Windows SmartScreen may say it is from an unknown publisher: *More info* -> *Run anyway*.
3. The first launch takes a few extra seconds while the music is composed; after that it starts quickly.

Your progress is saved in `%APPDATA%\\GentsAndGambits`. Coming from an older copy? Put its `save.json` next to the exe
before the first launch and it is taken over.

**Updates:** the game checks this page when it starts and updates itself (Settings > Game > Updates).

This download is the public edition: a few third-party sounds, songs and pictures used in private copies are not
included; the game draws, synthesizes and composes its own instead.

## Co-op

One player hosts (HOST CO-OP), the others JOIN GAME with the host's address (port 47474, changeable in Settings).
Up to 8 players.

## What's new in v{up['version']}: {up['title']}

{notes_md(up)}

Every version: [CHANGELOG.md](CHANGELOG.md).
"""


def put_file(path, text, message):
    """Create or update one file in the repo through the API (no local clone needed)."""
    r = gh("api", f"repos/{REPO}/contents/{path}", check=False)
    sha = json.loads(r.stdout).get("sha") if r.returncode == 0 else None
    body = {"message": message, "content": base64.b64encode(text.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    gh("api", "-X", "PUT", f"repos/{REPO}/contents/{path}", "--input", "-", input=json.dumps(body))


def main():
    up = UPDATES[0]
    tag = f"v{up['version']}"
    os.makedirs(PAGE_DIR, exist_ok=True)
    files = {"README.md": readme_md(), "CHANGELOG.md": changelog_md(), "release_notes.md": release_notes(up)}
    for name, text in files.items():
        with open(os.path.join(PAGE_DIR, name), "w", encoding="utf-8") as f:
            f.write(text)
    print(f"{tag}: page written to {PAGE_DIR}")
    if "--dry-run" in sys.argv:
        return
    exe = os.path.join(ROOT, "dist", EXE_NAME)
    if "--no-build" not in sys.argv:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import build_exe
        exe = build_exe.build(public=not FULL)
        if not FULL and not build_exe.check_public(exe):
            raise SystemExit("the exe contains left-out files: not publishing")
        if not build_exe.selftest(exe):
            raise SystemExit("the exe failed its self-test: not publishing")
    if not os.path.exists(exe):
        raise SystemExit(f"no {exe}")
    # the repo (private) and its page
    if gh("repo", "view", REPO, check=False).returncode != 0:
        if FULL:
            raise SystemExit(f"{REPO} doesn't exist: create it and push the source first")
        gh("repo", "create", REPO, "--public", "--description",
           "Gents & Gambits: download the game (exe) and read the changelog")
        print(f"created {REPO}")
    if FULL:
        # the private repo is the source tree (its own README); make sure the version is pushed there
        if gh("api", f"repos/{REPO}/branches", check=False).returncode != 0:
            raise SystemExit(f"can't read {REPO}")
        print(f"full edition release on {REPO} (private)")
    else:
        put_file("README.md", files["README.md"], f"Page for {tag}")
        put_file("CHANGELOG.md", files["CHANGELOG.md"], f"Changelog for {tag}")
    # the release with the exe
    notes = os.path.join(PAGE_DIR, "release_notes.md")
    if gh("release", "view", tag, "--repo", REPO, check=False).returncode == 0:
        gh("release", "upload", tag, exe, "--repo", REPO, "--clobber")
        gh("release", "edit", tag, "--repo", REPO, "--notes-file", notes, "--title", f"{tag}: {up['title']}")
        print(f"updated release {tag}")
    else:
        gh("release", "create", tag, exe, "--repo", REPO, "--title", f"{tag}: {up['title']}", "--notes-file", notes,
           "--latest")
        print(f"published release {tag}")
    print(f"https://github.com/{REPO}")


if __name__ == "__main__":
    main()
