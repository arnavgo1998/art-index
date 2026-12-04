"""Draw docs/whats-inside.png and docs/how-it-works.png from build-report.md.

Run after a build: python3 docs/make_charts.py
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONTS = HERE / "fonts"
BG, INK, GREY, ORANGE, SAND, CARD, EDGE = "#f4f0e8", "#1d1d1b", "#6b6b66", "#e8692b", "#e7d6c3", "#fffcf5", "#d9d2c5"

SHORT = {
    "met": "The Met", "fitz": "Fitzwilliam, Cambridge", "nmai": "Smithsonian: American Indian", "moma": "MoMA",
    "nga": "National Gallery of Art", "aic": "Art Institute of Chicago", "mia": "Minneapolis Institute of Art",
    "tate": "Tate, London", "cma": "Cleveland Museum of Art", "chndm": "Smithsonian: Cooper Hewitt",
    "nmaahc": "Smithsonian: African American History", "fng": "Finnish National Gallery", "whitney": "Whitney",
    "walters": "The Walters", "mplus": "M+, Hong Kong", "wcma": "Williams College", "saam": "Smithsonian: American Art",
    "npg": "Smithsonian: Portrait Gallery", "fsg": "Smithsonian: Asian Art", "hmsg": "Smithsonian: Hirshhorn",
    "nmafa": "Smithsonian: African Art", "rijks": "Rijksmuseum, Amsterdam", "loc": "Library of Congress",
    "wikidata": "Wikidata: paintings worldwide", "smk": "SMK, Copenhagen", "nypl": "New York Public Library",
    "vam": "V&A, London", "uk-nmni": "National Museums NI", "uk-gac": "Government Art Collection, UK",
}
# Pictures fetched with one call to the museum (not stored as links), counted as pictures in the chart.
FETCHED = {"met"}


def font(name, size, bold=False):
    f = ImageFont.truetype(str(FONTS / name), size)
    if bold:
        try:
            f.set_variation_by_name("Bold")
        except Exception:  # noqa: BLE001
            pass
    return f


def report():
    text = (ROOT / "build-report.md").read_text()
    total = int(re.search(r"([\d,]+) records\.", text).group(1).replace(",", ""))
    rows = []
    for name, code, rec, img in re.findall(r"^\| (.+?) \(`([\w-]+)`\) \| ([\d,]+) \| ([\d,]+) \|", text, re.M):
        rows.append((code, int(rec.replace(",", "")), int(img.replace(",", ""))))
    return total, rows


def met_pictures():
    """The Met's public-domain works all have a picture via its API; take the count from the index if present."""
    import sqlite3
    for db in (ROOT / "art-index.sqlite", ROOT / "art-index-pictures.sqlite"):
        if db.exists():
            return sqlite3.connect(db).execute(
                "SELECT count(*) FROM artworks WHERE museum='met' AND public_domain=1").fetchone()[0]
    return None


def whats_inside(total, rows):
    met = met_pictures()
    rows = sorted(rows, key=lambda r: -r[1])
    W, top, step = 1800, 126, 34
    H = top + step * len(rows) + 80
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((40, 30), "What's inside", font=font("Lora.ttf", 44, True), fill=INK)
    f = font("Inter.ttf", 20)
    sub = f"{total:,} works from {len(rows)} collections."
    d.text((40, 82), sub, font=f, fill=GREY)
    x = 40 + d.textlength(sub, font=f) + 18
    d.rectangle((x, 84, x + 18, 102), fill=ORANGE)
    d.text((x + 26, 82), "with a picture you can download", font=f, fill=GREY)
    x += 26 + d.textlength("with a picture you can download", font=f) + 26
    d.rectangle((x, 84, x + 18, 102), fill=SAND)
    d.text((x + 26, 82), "catalogue record only", font=f, fill=GREY)
    left, maxw = 430, 1200
    big = max(r[1] for r in rows)
    fl, fn = font("Inter.ttf", 19), font("Inter.ttf", 17)
    for i, (code, rec, img) in enumerate(rows):
        y = top + i * step
        if code in FETCHED and met:
            img = met
        label = SHORT.get(code, code)
        d.text((left - 14 - d.textlength(label, font=fl), y + 2), label, font=fl, fill=INK)
        w = max(2, rec / big * maxw)
        d.rectangle((left, y, left + w, y + 22), fill=SAND)
        d.rectangle((left, y, left + max(2, img / big * maxw), y + 22), fill=ORANGE)
        d.text((left + w + 10, y + 2), f"{rec:,}", font=fn, fill=GREY)
    d.text((40, H - 40), "For the Met, \"with a picture\" means the picture is fetched with one call to the museum. "
           "Source: build-report.md.", font=font("Inter.ttf", 16), fill=GREY)
    im.save(HERE / "whats-inside.png", optimize=True)


def how_it_works(n, sizes):
    W, H = 1800, 560
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((40, 30), "How it works", font=font("Lora.ttf", 40, True), fill=INK)
    h2, body, mono = font("Lora.ttf", 30, True), font("Inter.ttf", 20), font("DejaVuSansMono.ttf", 19)
    boxes = [(40, "%d collections' open data" % n,
              ["The Met, MoMA, the Rijksmuseum,", "the V&A, Chicago, the Library of", "Congress, the Smithsonian...", "",
               "spreadsheets, APIs, data dumps,", "200,000 little files, 18 formats"], body, GREY),
             (660, "A yearly build", ["GitHub Action, every January", "and whenever a museum is added", "",
                                     "sources.py reads each format", "into the same 23 fields",
                                     "SQLite + full-text search index", "published as a release"], body, GREY),
             (1280, "You", ['art.py get --pictures', 'art.py search "storm" --images', "art.py show met:45434",
                            "art.py image met:45434", "", "", "or open the file in any SQL tool"], mono, ORANGE)]
    for x, title, lines, f, colour in boxes:
        d.rounded_rectangle((x, 120, x + 480, 480), radius=16, fill=CARD, outline=EDGE, width=2)
        if title == "A yearly build":
            d.rectangle((x, 120, x + 480, 128), fill=ORANGE)
        d.text((x + 28, 150), title, font=h2, fill=INK)
        for i, line in enumerate(lines):
            last = i == len(lines) - 1 and f is mono
            d.text((x + 28, 208 + i * 36), line, font=body if last else f, fill=GREY if last else colour)
    for x in (532, 1152):
        d.line((x, 300, x + 100, 300), fill=INK, width=3)
        d.polygon([(x + 116, 300), (x + 98, 290), (x + 98, 310)], fill=INK)
    d.text((40, 512), f"Two editions: everything (about {sizes[0]}), or only works with a downloadable picture "
           f"(about {sizes[1]}).", font=font("Inter.ttf", 19), fill=GREY)
    im.save(HERE / "how-it-works.png", optimize=True)


if __name__ == "__main__":
    import sys
    total, rows = report()
    whats_inside(total, rows)
    full, pics = (sys.argv[1:3] + ["", ""])[:2]
    how_it_works(len(rows), (full or "1.2 GB", pics or "930 MB"))
    print(f"{total:,} works, {len(rows)} collections")
