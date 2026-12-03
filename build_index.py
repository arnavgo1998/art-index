"""Build art-index.sqlite from museums' open data (see sources.py for the list).

    python3 build_index.py               # download every source, then build
    python3 build_index.py --no-fetch    # build from what is already in data/raw/
    python3 build_index.py --only met,nga

Output: art-index.sqlite (table `artworks`, full-text table `search`, `museums`,
`meta`) and art-index.sqlite.gz, the file published on the Releases page.
A source that fails is skipped and reported in `museums` and in build-report.md.
"""
import gzip
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

from sources import RAW, SOURCES

HERE = Path(__file__).resolve().parent
DB = HERE / "art-index.sqlite"
UA = {"User-Agent": "art-index (github.com/arnavgo1998/art-index)"}

COLS = ["uid", "museum", "object_id", "title", "artist", "artist_bio", "date", "year_from", "year_to",
        "culture", "kind", "medium", "department", "tags", "description", "public_domain", "highlight",
        "image_url", "iiif", "image_w", "image_h", "page_url", "credit"]

SCHEMA = """
CREATE TABLE artworks (
  rowid INTEGER PRIMARY KEY,
  uid TEXT UNIQUE,          -- source:id, e.g. met:45434, nga:1138, si:fsg_F1907.115
  museum TEXT,              -- museum code (see the museums table)
  object_id TEXT,           -- the museum's own id or accession number
  title TEXT, artist TEXT, artist_bio TEXT,
  date TEXT,                -- as the museum writes it
  year_from INTEGER, year_to INTEGER,   -- negative = BCE
  culture TEXT,             -- culture, nationality or place
  kind TEXT,                -- classification or object type (Painting, Print, ...)
  medium TEXT, department TEXT,
  tags TEXT,                -- subject tags or topics, where the museum gives them
  description TEXT,         -- curator text, label copy or image description
  public_domain INTEGER,    -- 1 open access / CC0 image, 0 not, NULL unknown
  highlight INTEGER,        -- 1 if the museum flags it as a highlight or timeline work
  image_url TEXT,           -- a direct image link where the data has one
  iiif TEXT,                -- IIIF image base where available: ask for any size
  image_w INTEGER, image_h INTEGER,
  page_url TEXT,            -- the object's page on the museum's site
  credit TEXT
);
CREATE VIRTUAL TABLE search USING fts5(
  title, artist, culture, kind, medium, tags, description,
  tokenize = 'porter unicode61 remove_diacritics 2'
);
CREATE TABLE museums (code TEXT PRIMARY KEY, name TEXT, city TEXT, repo TEXT, records INTEGER,
                      with_images INTEGER, images TEXT, status TEXT);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""


def download(url, dest, append=False, tries=4):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
                if hasattr(dest, "write"):
                    shutil.copyfileobj(r, dest, 1 << 20)
                    if append:
                        dest.write(b"\n")
                else:
                    tmp = Path(str(dest) + ".part")
                    with open(tmp, "wb") as f:
                        shutil.copyfileobj(r, f, 1 << 20)
                    tmp.replace(dest)
            return
        except Exception as e:  # noqa: BLE001
            if attempt == tries - 1:
                raise
            print(f"    retry {attempt + 1} {url}: {e}", flush=True)
            time.sleep(5 * (attempt + 1))


def fetch(src):
    RAW.mkdir(parents=True, exist_ok=True)
    if "files" in src:
        for name, url in src["files"].items():
            download(url, RAW / name)
    if "git" in src:
        dest = RAW / src["id"]
        if dest.exists():
            subprocess.run(["git", "-C", str(dest), "pull", "-q", "--depth", "1"], check=True)
        else:
            subprocess.run(["git", "clone", "-q", "--depth", "1", src["git"], str(dest)], check=True)
    if "fetch" in src:
        src["fetch"](download)


PICS = HERE / "art-index-pictures.sqlite"
HAS_PICTURE = "image_url IS NOT NULL OR iiif IS NOT NULL OR (museum = 'met' AND public_domain = 1)"


def make_pictures():
    """The pictures edition: only works whose image can be fetched (smaller, for quick downloads)."""
    if PICS.exists():
        PICS.unlink()
    con = sqlite3.connect(PICS)
    con.executescript(SCHEMA)
    con.execute(f"ATTACH DATABASE '{DB}' AS full")
    cols = ",".join(["rowid"] + COLS)
    con.execute(f"INSERT INTO artworks ({cols}) SELECT {cols} FROM full.artworks WHERE {HAS_PICTURE}")
    con.execute("INSERT INTO museums SELECT * FROM full.museums")
    con.execute("INSERT INTO meta SELECT * FROM full.meta")
    n = con.execute("SELECT count(*) FROM artworks").fetchone()[0]
    con.execute("UPDATE meta SET value = ? WHERE key = 'records'", (str(n),))
    con.execute("INSERT INTO meta VALUES ('edition', 'pictures')")
    con.commit()
    con.execute("DETACH DATABASE full")
    con.execute("""INSERT INTO search (rowid, title, artist, culture, kind, medium, tags, description)
                   SELECT rowid, title, artist, culture, kind, medium, tags, description FROM artworks""")
    for col in ("museum", "year_from", "public_domain", "highlight", "kind", "artist"):
        con.execute(f"CREATE INDEX idx_{col} ON artworks({col})")
    con.commit()
    con.execute("INSERT INTO search(search) VALUES ('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    return n


def build(sources, do_fetch):
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    insert = f"INSERT OR IGNORE INTO artworks ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})"
    report = []
    fetch_errors = {}
    if do_fetch:
        # Downloads run side by side: the slow, page-by-page APIs (V&A, Library of Congress, SMK)
        # take hours on their own, so they mustn't queue behind each other.
        from concurrent.futures import ThreadPoolExecutor

        def get(src):
            t0 = time.time()
            print(f"fetch {src['id']}", flush=True)
            try:
                fetch(src)
                print(f"fetched {src['id']} in {time.time() - t0:.0f}s", flush=True)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                fetch_errors[src["id"]] = e

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(get, [s for s in sources if not s.get("skip_fetch")]))
    for src in sources:
        t0, status = time.time(), "ok"
        try:
            if src["id"] in fetch_errors:
                raise fetch_errors[src["id"]]
            n, batch = 0, []
            src["codes"] = set()
            for r in src["parse"]():
                src["codes"].add(r["museum"])
                batch.append(tuple(r[c] for c in COLS))
                n += 1
                if len(batch) >= 20000:
                    con.executemany(insert, batch)
                    batch = []
            con.executemany(insert, batch)
            con.commit()
        except Exception as e:  # noqa: BLE001
            con.rollback()
            status = f"failed: {type(e).__name__}: {e}"[:300]
            traceback.print_exc()
            n = 0
        report.append((src, n, status, time.time() - t0))
        print(f"{src['id']}: {n:,} ({status}, {time.time() - t0:.0f}s)", flush=True)

    con.execute("""INSERT INTO search (rowid, title, artist, culture, kind, medium, tags, description)
                   SELECT rowid, title, artist, culture, kind, medium, tags, description FROM artworks""")
    for col in ("museum", "year_from", "public_domain", "highlight", "kind", "artist"):
        con.execute(f"CREATE INDEX idx_{col} ON artworks({col})")
    for src, n, status, _ in report:
        codes = sorted(src.get("codes") or [])
        for code in codes or [src["id"]]:
            rec, img = con.execute("SELECT count(*), count(image_url) + count(iiif) - count(iiif * (image_url IS NOT NULL)) "
                                   "FROM artworks WHERE museum = ?", (code,)).fetchone()
            S = __import__("sources")
            name = src["name"] if code == src["id"] else (S.CODE_NAMES.get(code) or S.SI_UNITS.get(code, code))
            con.execute("INSERT OR REPLACE INTO museums VALUES (?,?,?,?,?,?,?,?)",
                        (code, name, src["city"], src["repo"], rec, img, src["images"], status))
    total = con.execute("SELECT count(*) FROM artworks").fetchone()[0]
    con.executemany("INSERT INTO meta VALUES (?, ?)", [("built", time.strftime("%Y-%m-%d")), ("records", str(total))])
    con.commit()
    con.execute("INSERT INTO search(search) VALUES ('optimize')")
    con.commit()
    con.execute("VACUUM")

    lines = [f"# Build report, {time.strftime('%Y-%m-%d')}", "", f"{total:,} records.", "",
             "| Museum | Records | With image links | Status |", "|---|---:|---:|---|"]
    for code, name, rec, img, status in con.execute(
            "SELECT code, name, records, with_images, status FROM museums ORDER BY records DESC"):
        lines.append(f"| {name} (`{code}`) | {rec:,} | {img:,} | {status} |")
    con.close()
    pics = make_pictures()
    lines.insert(3, f"Pictures edition (`{PICS.name}`): {pics:,} works with a picture that can be downloaded.")
    lines.insert(4, "")
    (HERE / "build-report.md").write_text("\n".join(lines) + "\n")
    mb = lambda p: p.stat().st_size / 1e6
    for db in (DB, PICS):
        with open(db, "rb") as src, gzip.open(str(db) + ".gz", "wb", compresslevel=9) as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        print(f"{db.name}: {mb(db):.0f} MB; .gz: {mb(Path(str(db) + '.gz')):.0f} MB")
    print(f"{total:,} records; {pics:,} with pictures")
    return report


def arg(name):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return next((a.split("=", 1)[1] for a in sys.argv if a.startswith(name + "=")), None)


if __name__ == "__main__":
    only = arg("--only")
    chosen = [s for s in SOURCES if not only or s["id"] in only.split(",")]
    if "--fetch-only" in sys.argv:
        # Used by the yearly workflow to download the slow, page-by-page sources in their own jobs.
        for s in chosen:
            fetch(s)
        sys.exit(0)
    # --cached vam,loc: those sources' downloads are already in data/raw, so don't fetch them again.
    cached = set((arg("--cached") or "").split(",")) - {""}
    for s in chosen:
        if s["id"] in cached:
            s["skip_fetch"] = True
    rep = build(chosen, "--no-fetch" not in sys.argv)
    if all(n == 0 for _, n, _, _ in rep):
        sys.exit("nothing built")
