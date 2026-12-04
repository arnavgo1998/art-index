#!/usr/bin/env python3
"""Search nearly five million artworks from 29 museums and libraries, offline. Python standard library only.

  python3 art.py get                                   # download the latest index (refreshed yearly)
  python3 art.py get --pictures                        # or the smaller edition: works with pictures only
  python3 art.py search "storm bridge"                 # ranked results
  python3 art.py search "debtors prison" --pd --images --from 1600 --to 1800
  python3 art.py search "raga" --museum met,cma,fsg --kind painting --limit 30
  python3 art.py search 'artist:hokusai wave' --highlights
  python3 art.py show met:45434                        # everything known about one work
  python3 art.py image met:45434 wave.jpg --size 3000  # download its picture
  python3 art.py museums                               # what's inside, by museum

Search syntax is SQLite FTS5: words are ANDed; use "quotes" for phrases, OR, NOT,
prefix* and column filters like title:, artist:, culture:, kind:, medium:, tags:,
description:. Results rank text relevance first, then museum highlights and works
with images.
"""
import argparse
import gzip
import json
import shutil
import sqlite3
import sys
import time
import textwrap
import urllib.request
from pathlib import Path

REPO = "arnavgo1998/art-index"
URL = f"https://github.com/{REPO}/releases/latest/download/art-index.sqlite.gz"
PICS_URL = f"https://github.com/{REPO}/releases/latest/download/art-index-pictures.sqlite.gz"
HERE = Path(__file__).resolve().parent
DB = Path(__import__("os").environ.get("ART_INDEX_DB", HERE / "art-index.sqlite"))
UA = {"User-Agent": f"art-index (github.com/{REPO})", "AIC-User-Agent": f"art-index (github.com/{REPO})"}


def connect():
    if not DB.exists():
        sys.exit(f"No index at {DB}. Run: python3 art.py get")
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True)


def cmd_get(a):
    tmp = Path(str(DB) + ".gz.part")
    print(f"Downloading {a.url or (PICS_URL if a.pictures else URL)} ...", file=sys.stderr)
    url = a.url or (PICS_URL if a.pictures else URL)
    # The file is large (around 1 GB), and a long download can be cut off part-way, so pick up where it
    # stopped (an HTTP Range request) until the whole file is here.
    tmp.unlink(missing_ok=True)
    total = None
    for attempt in range(8):
        have = tmp.stat().st_size if tmp.exists() else 0
        if total is not None and have >= total:
            break
        headers = dict(UA, **({"Range": f"bytes={have}-"} if have else {}))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=300) as r:
                if have and r.status != 206:          # server ignored the range: start over
                    have = 0
                    tmp.unlink(missing_ok=True)
                length = r.headers.get("Content-Length")
                if total is None and length:
                    total = have + int(length)
                with open(tmp, "ab") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
        except Exception as e:  # noqa: BLE001
            print(f"  download interrupted ({e}); resuming", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
            continue
        if total is None or tmp.stat().st_size >= total:
            break
        print(f"  got {tmp.stat().st_size:,} of {total:,} bytes; resuming", file=sys.stderr)
    else:
        sys.exit("The download kept failing; try again later.")
    with gzip.open(tmp, "rb") as src, open(str(DB) + ".part", "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    Path(str(DB) + ".part").replace(DB)
    tmp.unlink()
    con = connect()
    built, n = (dict(con.execute("SELECT key, value FROM meta")).get(k) for k in ("built", "records"))
    print(f"Ready: {DB} ({int(n):,} artworks, built {built})")


def fts_query(q):
    """Let plain words through as-is; quote anything FTS5 would choke on."""
    out = []
    for tok in q.replace("'", " ").split():
        if tok.upper() in ("AND", "OR", "NOT") or tok.startswith('"') or tok.endswith('"') or tok.endswith("*") \
                or (":" in tok and tok.split(":")[0] in ("title", "artist", "culture", "kind", "medium", "tags", "description")):
            out.append(tok)
        else:
            out.append('"' + tok.replace('"', "") + '"')
    return " ".join(out)


def cmd_search(a):
    con = connect()
    where, args = ["search MATCH ?"], [fts_query(a.query)]
    if a.museum:
        codes = a.museum.split(",")
        where.append(f"a.museum IN ({','.join('?' * len(codes))})")
        args += codes
    if a.pd:
        where.append("a.public_domain = 1")
    if a.images:
        where.append("(a.image_url IS NOT NULL OR a.iiif IS NOT NULL OR (a.museum = 'met' AND a.public_domain = 1))")
    if a.highlights:
        where.append("a.highlight = 1")
    if a.year_from is not None:
        where.append("a.year_to >= ?")
        args.append(a.year_from)
    if a.year_to is not None:
        where.append("a.year_from <= ?")
        args.append(a.year_to)
    if a.kind:
        where.append("a.kind LIKE ?")
        args.append(f"%{a.kind}%")
    sql = f"""SELECT a.uid, a.title, a.artist, a.date, a.museum, a.kind, a.public_domain, a.highlight,
                     (a.image_url IS NOT NULL OR a.iiif IS NOT NULL) AS img, a.page_url,
                     bm25(search, 10.0, 6.0, 3.0, 2.0, 2.0, 5.0, 2.5)
                     - 2.0 * a.highlight - 1.0 * (a.image_url IS NOT NULL OR a.iiif IS NOT NULL) AS score
              FROM search JOIN artworks a ON a.rowid = search.rowid
              WHERE {' AND '.join(where)} ORDER BY score LIMIT ?"""
    rows = con.execute(sql, args + [a.limit]).fetchall()
    words = args[0].split()
    if not rows and len(words) > 1 and not any(w in ("OR", "AND", "NOT") for w in words):
        args[0] = " OR ".join(words)        # nothing has every word: rank the best partial matches
        rows = con.execute(sql, args + [a.limit]).fetchall()
        if rows and not a.json:
            print("(no work has every word; showing the closest)", file=sys.stderr)
    if a.json:
        keys = ["uid", "title", "artist", "date", "museum", "kind", "public_domain", "highlight", "has_image", "page_url"]
        print(json.dumps([dict(zip(keys, r[:10])) for r in rows], ensure_ascii=False, indent=1))
        return
    if not rows:
        print("No matches. Try fewer words, OR, or a prefix like paint*.")
    for r in rows:
        uid, title, artist, date, museum, kind, pd, hl, img = r[:9]
        marks = "".join(m for m, on in (("★", hl), ("◉", img), ("PD", pd == 1)) if on)
        print(f"{uid:<26} {(title or '')[:60]:<60}  {(artist or '')[:28]:<28} {(date or '')[:16]:<16} {marks}")


def cmd_show(a):
    con = connect()
    con.row_factory = sqlite3.Row
    r = con.execute("SELECT * FROM artworks WHERE uid = ?", (a.uid,)).fetchone()
    if not r:
        sys.exit(f"No artwork {a.uid}")
    d = {k: r[k] for k in r.keys() if k != "rowid" and r[k] not in (None, "")}
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return
    for k, v in d.items():
        print(f"{k:>14}: " + textwrap.fill(str(v), 100, subsequent_indent=" " * 16))


def image_url(r, size):
    uid, museum, oid, url, iiif = r
    if iiif and museum == "aic":
        return f"{iiif}/full/{min(size, 843)},/0/default.jpg"   # Chicago serves 843 px to everyone
    if iiif:
        return f"{iiif}/full/!{size},{size}/0/default.jpg"
    if museum == "met":
        api = f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}"
        with urllib.request.urlopen(urllib.request.Request(api, headers=UA), timeout=60) as resp:
            meta = json.load(resp)
        return meta.get("primaryImage") or meta.get("primaryImageSmall") or None
    if museum == "aic":
        api = f"https://api.artic.edu/api/v1/artworks/{oid}?fields=image_id"
        with urllib.request.urlopen(urllib.request.Request(api, headers=UA), timeout=60) as resp:
            iid = json.load(resp)["data"].get("image_id")
        return f"https://www.artic.edu/iiif/2/{iid}/full/{min(size, 1686)},/0/default.jpg" if iid else None
    return url


def cmd_image(a):
    con = connect()
    r = con.execute("SELECT uid, museum, object_id, image_url, iiif FROM artworks WHERE uid = ?", (a.uid,)).fetchone()
    if not r:
        sys.exit(f"No artwork {a.uid}")
    url = image_url(r, a.size)
    if not url:
        sys.exit("No image link for this work. Try its page: python3 art.py show " + a.uid)
    if a.url_only:
        print(url)
        return
    out = a.out or f"{a.uid.replace(':', '-')}.jpg"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as resp, open(out, "wb") as f:
        shutil.copyfileobj(resp, f)
    print(out)


def cmd_museums(a):
    con = connect()
    meta = dict(con.execute("SELECT key, value FROM meta"))
    print(f"{int(meta['records']):,} artworks, built {meta['built']}\n")
    for code, name, city, n, img, status in con.execute(
            "SELECT code, name, city, records, with_images, status FROM museums ORDER BY records DESC"):
        print(f"{code:<8} {name[:52]:<52} {city:<14} {n:>9,}  {img:>9,} with image links  {'' if status == 'ok' else status}")


def main():
    import signal
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)   # quiet when piped into head
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("get", help="download the latest index")
    g.add_argument("--url")
    g.add_argument("--pictures", action="store_true", help="the smaller edition: only works with a picture")
    g.set_defaults(fn=cmd_get)
    s = sub.add_parser("search", help="search the index")
    s.add_argument("query")
    s.add_argument("--museum", help="comma-separated codes, e.g. met,nga,fsg (see: art.py museums)")
    s.add_argument("--pd", action="store_true", help="public domain / open access only")
    s.add_argument("--images", action="store_true", help="only works with a picture we can fetch")
    s.add_argument("--highlights", action="store_true", help="museum highlights only")
    s.add_argument("--from", dest="year_from", type=int)
    s.add_argument("--to", dest="year_to", type=int)
    s.add_argument("--kind", help="e.g. painting, print, photograph, textile")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_search)
    sh = sub.add_parser("show", help="everything about one artwork")
    sh.add_argument("uid")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(fn=cmd_show)
    im = sub.add_parser("image", help="download an artwork's picture")
    im.add_argument("uid")
    im.add_argument("out", nargs="?")
    im.add_argument("--size", type=int, default=2400, help="longest side, for IIIF sources")
    im.add_argument("--url-only", action="store_true")
    im.set_defaults(fn=cmd_image)
    m = sub.add_parser("museums", help="what's inside")
    m.set_defaults(fn=cmd_museums)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
