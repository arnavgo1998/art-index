"""Download one slow, page-by-page source (vam or loc) a bit at a time, across runs.

The "catalogue-cache" release holds, per source:
  <id>.jsonl.gz + <id>.complete           the last finished download (reused for a year)
  <id>.partial.jsonl.gz + <id>.progress.json   a download still being built, continued each run

Each run: reuse the finished copy if it is under a year old and nothing is in progress; otherwise
continue (or start) the partial download until the time limit, save it back, and promote it once
it is finished. data/raw/<id>.jsonl is left holding the best copy for the build: the finished one
if there is one, else the partial one.

  python3 tools/slow_cache.py vam [--refresh]
"""
import gzip
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sources  # noqa: E402

RAW = sources.RAW
TAG = "catalogue-cache"


def gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def gz(src, dst):
    with open(src, "rb") as a, gzip.open(dst, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1 << 20)


def gunzip(src, dst):
    with gzip.open(src, "rb") as a, open(dst, "wb") as b:
        shutil.copyfileobj(a, b, 1 << 20)


def main(sid, refresh):
    RAW.mkdir(parents=True, exist_ok=True)
    cache = RAW / "cache"
    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir()
    if gh("release", "view", TAG, check=False).returncode != 0:
        gh("release", "create", TAG, "--title", "Saved catalogues (V&A, Library of Congress)", "--latest=false",
           "--notes", "Downloads of the page-by-page sources, built up a bit each run and reused for a year.")
    gh("release", "download", TAG, "-p", f"{sid}.*", "-D", str(cache), check=False)
    have = {p.name for p in cache.iterdir()}
    print("saved:", sorted(have) or "nothing")

    finished = f"{sid}.jsonl.gz" in have and f"{sid}.complete" in have
    age = None
    if finished:
        saved = (cache / f"{sid}.complete").read_text().strip()
        age = (time.time() - time.mktime(time.strptime(saved, "%Y-%m-%d"))) / 86400
        print(f"finished copy from {saved} ({age:.0f} days old)")
    in_progress = f"{sid}.progress.json" in have

    if finished and age < 365 and not refresh and not in_progress:
        gunzip(cache / f"{sid}.jsonl.gz", RAW / f"{sid}.jsonl")
        print("reusing the finished copy")
        return

    # Continue (or start) the partial download.
    for name in (f"{sid}.jsonl", f"{sid}.progress.json", f"{sid}.complete"):
        (RAW / name).unlink(missing_ok=True)
    if in_progress:
        (cache / f"{sid}.progress.json").replace(RAW / f"{sid}.progress.json")
        if f"{sid}.partial.jsonl.gz" in have:
            gunzip(cache / f"{sid}.partial.jsonl.gz", RAW / f"{sid}.jsonl")
        print("continuing the download in progress")
    else:
        print("starting a new download")
    next(s for s in sources.SOURCES if s["id"] == sid)["fetch"](None)

    if (RAW / f"{sid}.complete").exists():
        gz(RAW / f"{sid}.jsonl", RAW / f"{sid}.jsonl.gz")
        gh("release", "upload", TAG, str(RAW / f"{sid}.jsonl.gz"), str(RAW / f"{sid}.complete"), "--clobber")
        for old in (f"{sid}.partial.jsonl.gz", f"{sid}.progress.json"):
            if old in have:
                gh("release", "delete-asset", TAG, old, "--yes", check=False)
        print("finished: saved as the new copy")
        return

    gz(RAW / f"{sid}.jsonl", RAW / f"{sid}.partial.jsonl.gz")
    gh("release", "upload", TAG, str(RAW / f"{sid}.partial.jsonl.gz"), str(RAW / f"{sid}.progress.json"), "--clobber")
    print("not finished: progress saved for the next run")
    if finished:
        gunzip(cache / f"{sid}.jsonl.gz", RAW / f"{sid}.jsonl")
        print("the build uses the previous finished copy meanwhile")


if __name__ == "__main__":
    main(sys.argv[1], "--refresh" in sys.argv)
