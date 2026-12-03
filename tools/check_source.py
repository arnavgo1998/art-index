"""Print what one source produced in art-index.sqlite: counts, samples, and whether picture links load."""
import json
import random
import sqlite3
import sys
import urllib.request

con = sqlite3.connect("art-index.sqlite")
con.row_factory = sqlite3.Row
for row in con.execute("SELECT code, name, records, with_images, status FROM museums"):
    print(f"MUSEUM {row['code']}: {row['records']:,} records, {row['with_images']:,} with image links, {row['status']}")
rows = con.execute("SELECT * FROM artworks").fetchall()
random.seed(1)
for r in random.sample(rows, min(4, len(rows))):
    print("SAMPLE", json.dumps({k: (str(r[k])[:100] if r[k] is not None else None) for k in
                                ("uid", "title", "artist", "date", "year_from", "kind", "culture", "public_domain", "image_url", "page_url")},
                               ensure_ascii=False))
with_img = [r for r in rows if r["image_url"]]
ok = 0
import time
for r in random.sample(with_img, min(6, len(with_img))):
    time.sleep(2)
    try:
        req = urllib.request.Request(r["image_url"], headers={"User-Agent": "art-index (github.com/arnavgo1998/art-index)", "AIC-User-Agent": "art-index (github.com/arnavgo1998/art-index)"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read(2048)
        good = resp.status == 200 and (data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG" or b"JFIF" in data[:20])
        ok += good
        print("IMAGE", "ok " if good else "odd", resp.status, r["image_url"][:110])
    except Exception as e:  # noqa: BLE001
        print("IMAGE fail", r["image_url"][:110], e)
print(f"IMAGES {ok}/{min(6, len(with_img))} loaded")
