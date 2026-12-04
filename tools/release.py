"""Publish a version of the game: the full exe as a release on the private repo (mylesVDH/gents-and-gambits-private,
which also holds the source). There is one edition, the full one.

    python tools/release.py              build + self-test the exe, publish the release
    python tools/release.py --no-build   reuse dist/GentsAndGambits.exe
    python tools/release.py --dry-run    only write build/page/CHANGELOG.md and the release notes

The version and its notes come from game/changelog.py (the newest entry): bump the version there first. The in-game
updater (game/updater.py) reads the latest release. Updates on every PC: set GG_UPDATE_TOKEN to a fine-grained
GitHub token with read-only "Contents" access to the private repo before building; the build puts it in the exe
(never in git). Without it the exe updates itself on PCs signed in to GitHub with access to the repo.
Needs the GitHub CLI (`gh`) signed in to an account that owns the repo.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from game.changelog import UPDATES  # noqa: E402
from game.updater import PRIVATE_REPO, EXE_NAME  # noqa: E402

REPO = PRIVATE_REPO

PAGE_DIR = os.path.join(ROOT, "build", "page")


def gh(*args, check=True, input=None):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=input)
    if check and r.returncode != 0:
        raise SystemExit(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()}")
    return r


def notes_md(up):
    return "\n".join(f"- {n}" for n in up["notes"])


def release_notes(up):
    return (f"## {up['title']}\n\n{notes_md(up)}\n\n"
            f"**Private: every original file included. Don't share this exe outside the group.**\n"
            f"It updates itself from this repo; otherwise download new versions here.\n\n"
            f"**Mac (Intel):** GentsAndGambits-mac.zip (it appears here a few minutes after the exe). Unzip it and "
            f"drag Gents & Gambits into Applications. The first time, macOS blocks it because it isn't from the "
            f"App Store: open System Settings > Privacy & Security, scroll down and click Open Anyway (on older "
            f"macOS: right-click the app > Open).\n")


def changelog_md():
    out = ["# Gents & Gambits: changelog", ""]
    for up in UPDATES:
        out += [f"## v{up['version']}: {up['title']} ({up['date']})", "", notes_md(up), ""]
    return "\n".join(out)


def main():
    up = UPDATES[0]
    tag = f"v{up['version']}"
    os.makedirs(PAGE_DIR, exist_ok=True)
    files = {"CHANGELOG.md": changelog_md(), "release_notes.md": release_notes(up)}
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
        exe = build_exe.build()
        if not build_exe.selftest(exe):
            raise SystemExit("the exe failed its self-test: not publishing")
    if not os.path.exists(exe):
        raise SystemExit(f"no {exe}")
    # the private repo holds the source; the release goes there
    if gh("api", f"repos/{REPO}/branches", check=False).returncode != 0:
        raise SystemExit(f"can't read {REPO}: create it and push the source first")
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
    # the Mac app (Intel) is built on GitHub's Intel Mac (.github/workflows/mac.yml) and lands on the same release
    r = gh("workflow", "run", "mac.yml", "--repo", REPO, "-f", f"tag={tag}", check=False)
    print("Mac build started on GitHub" if r.returncode == 0 else f"note: Mac build not started: {r.stderr.strip()}")
    print(f"https://github.com/{REPO}")


if __name__ == "__main__":
    main()
