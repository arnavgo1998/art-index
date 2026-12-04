"""Make the README's showcase pictures from the live index.

Run by .github/workflows/showcase.yml (GitHub's machines can reach the museums'
image servers). Locally: python3 docs/make_showcase.py  (needs Pillow and the index).
Only public-domain / open-access works are used, so the pictures can live in the repo.
"""
import io
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
FONTS = DOCS / "fonts"
CACHE = DOCS / ".cache"
INK, PAPER, MUTED, ACCENT = (24, 23, 26), (246, 241, 232), (110, 104, 98), (233, 106, 40)
UA = {"User-Agent": "art-index showcase (github.com/arnavgo1998/art-index)", "AIC-User-Agent": "art-index (github.com/arnavgo1998/art-index)"}
NAMES = {"met": "The Met", "nga": "National Gallery of Art", "cma": "Cleveland Museum of Art", "walters": "The Walters",
         "fsg": "Freer Gallery, Smithsonian", "npg": "National Portrait Gallery", "saam": "Smithsonian American Art",
         "chndm": "Cooper Hewitt", "nmafa": "National Museum of African Art", "fitz": "The Fitzwilliam", "aic": "Art Institute of Chicago",
         "rijks": "Rijksmuseum", "nypl": "New York Public Library", "smk": "SMK, Copenhagen", "loc": "Library of Congress",
         "wikidata": "via Wikidata", "vam": "V&A", "moma": "MoMA", "tate": "Tate", "mia": "Minneapolis Institute of Art"}

# The mosaic: one strong public-domain work from across the museums.
HERO = ["met:45434", "rijks:SK-A-2344", "nga:1236", "aic:27992", "cma:136959", "si:fsg_F1906.103a-b", "smk:KMS3696", "met:435809",
        "rijks:SK-C-5", "nga:9857", "si:chndm_1940-120-30", "aic:20684", "met:437980", "walters:16763", "rijks:SK-A-3262",
        "cma:136510", "nypl:b8d20d90-cd89-0132-ef86-58d385a7bbd0", "si:nmafa_2005-6-189", "rijks:SK-A-4", "met:435868",
        "si:fsg_F1911.32a-b", "smk:KKS1195", "cma:74228", "met:459052", "si:npg_NPG.80.140"]

# Searches shown as results strips: (query, extra options).
SEARCHES = [("storm", ["--images", "--pd"]),
            ("raga", ["--images", "--pd", "--from", "1550", "--to", "1850"]),
            ("night ocean", ["--images", "--pd"]),
            ("copenhagen", ["--images", "--pd"]),
            ("winter skating", ["--images", "--pd"]),
            ("moon", ["--images", "--pd"]),
            ("tulip", ["--images", "--pd"])]


def font(name, size, weight=None):
    f = ImageFont.truetype(str(FONTS / name), size)
    if weight:
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
    return f


def art(*args):
    return subprocess.run([sys.executable, str(ROOT / "art.py"), *args], capture_output=True, text=True, check=True).stdout


def record(uid):
    return json.loads(art("show", uid, "--json"))


def picture(uid, size=900):
    CACHE.mkdir(exist_ok=True)
    path = CACHE / (uid.replace(":", "-").replace("/", "_") + ".jpg")
    if not path.exists():
        url = art("image", uid, "--url-only", "--size", str(size)).strip()
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
            data = r.read()
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((size, size))
        im.save(path, quality=90)
    return Image.open(path).convert("RGB")


def fit(d, text, f, width):
    """Shorten text with an ellipsis so it fits the width."""
    text = text or ""
    if d.textlength(text, font=f) <= width:
        return text
    while text and d.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return text.rstrip(" ,;:-") + "…"


def short(rec):
    artist = (rec.get("artist") or "").split(";")[0].split("(")[0].strip()
    for role in (", artist", ", maker", ", designer", ", author", ", printer", ", publisher", ", engraver", ", manufacturer"):
        if artist.lower().endswith(role):
            artist = artist[: -len(role)].strip()
    if ", " in artist:
        last, first = artist.split(", ", 1)
        # "Rijn, Rembrandt van" -> "Rembrandt van Rijn"; "Homer, American, 1836" stays "Homer"
        artist = f"{first} {last}" if len(first.split()) <= 3 and not any(ch.isdigit() for ch in first) else last
    museum = NAMES.get(rec["museum"], rec["museum"])
    return artist, museum


def hero():
    cols, rows, gap = 8, 3, 6
    W = 1800
    tw = (W - gap * (cols + 1)) // cols
    th = int(tw * 1.25)
    H = rows * th + gap * (rows + 1) + 70
    c = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(c)
    done, museums = 0, set()
    for uid in HERO:
        if done == cols * rows:
            break
        try:
            im, rec = picture(uid), record(uid)
        except Exception as e:  # noqa: BLE001
            print("skip", uid, e)
            continue
        r, k = divmod(done, cols)
        x, y = gap + k * (tw + gap), gap + r * (th + gap)
        c.paste(ImageOps.fit(im, (tw, th), method=Image.LANCZOS, centering=(0.5, 0.4)), (x, y))
        artist, museum = short(rec)
        band = Image.new("RGBA", (tw, 54), (0, 0, 0, 150))
        c.paste(band, (x, y + th - 54), band)
        d.text((x + 10, y + th - 48), fit(d, artist or rec.get("title"), font("Inter.ttf", 17, "SemiBold"), tw - 20), font=font("Inter.ttf", 17, "SemiBold"), fill=PAPER)
        d.text((x + 10, y + th - 26), museum[:30], font=font("Inter.ttf", 14, "Regular"), fill=(220, 214, 204))
        done += 1
        museums.add(rec["museum"])
    d.text((gap + 6, H - 52), f"{done} public-domain works from {len(museums)} museums, all found and fetched with art.py.",
           font=font("Lora.ttf", 24, "Regular"), fill=PAPER)
    c.save(DOCS / "hero.jpg", quality=86, optimize=True)


def strip(query, opts, n=5):
    rows = json.loads(art("search", query, *opts, "--limit", "40", "--json"))
    picked, seen = [], set()
    for r in rows:
        key = "".join(ch for ch in (r["title"] or "").lower() if ch.isalnum())[:16]
        if key in seen:
            continue
        try:
            im = picture(r["uid"])
        except Exception as e:  # noqa: BLE001
            print("skip", r["uid"], e)
            continue
        seen.add(key)
        picked.append((r, im))
        if len(picked) == n:
            break
    W, gap, th = 1800, 14, 330
    tw = (W - gap * (n + 1)) // n
    H = 90 + th + 120
    c = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(c)
    cmd = f'$ python3 art.py search "{query}" ' + " ".join(opts)
    d.rounded_rectangle([gap, 18, W - gap, 72], radius=10, fill=INK)
    d.text((gap + 22, 29), cmd, font=font("DejaVuSansMono.ttf", 26), fill=(240, 234, 224))
    for i, (r, im) in enumerate(picked):
        x = gap + i * (tw + gap)
        im = ImageOps.contain(im, (tw, th), method=Image.LANCZOS)
        c.paste(im, (x + (tw - im.width) // 2, 90 + (th - im.height)))
        artist, museum = short(r)
        ty = 90 + th + 14
        tf, sf = font("Lora.ttf", 21, "Bold"), font("Inter.ttf", 17)
        title = (r["title"] or "Untitled").split(" / ")[-1]   # the Met gives "Korean / Chinese / English"
        d.text((x, ty), fit(d, title, tf, tw - 6), font=tf, fill=INK)
        d.text((x, ty + 30), fit(d, ", ".join(v for v in (artist, r.get("date")) if v), sf, tw - 6), font=sf, fill=MUTED)
        d.text((x, ty + 54), museum, font=font("Inter.ttf", 16, "SemiBold"), fill=ACCENT)
    name = "search-" + query.replace(" ", "-") + ".jpg"
    c.save(DOCS / name, quality=86, optimize=True)
    print("wrote", name)


if __name__ == "__main__":
    hero()
    for q, o in SEARCHES:
        strip(q, o)
