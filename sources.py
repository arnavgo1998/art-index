"""The museums in art-index: where each one's data lives and how to read it.

Each source has an id, a fetch list (files to download into data/raw/) and a parser
that yields records in the common shape (see COLS in build_index.py). To add a museum,
add one entry to SOURCES at the bottom. A source that fails to download or parse is
skipped and reported; the rest of the index still builds.
"""
import collections
import csv
import glob
import tarfile
import time
import urllib.parse
import urllib.request
import gzip
import html
import json
import os
import re
from collections import defaultdict
from pathlib import Path

RAW = Path(__file__).resolve().parent / "data" / "raw"
csv.field_size_limit(10**9)
GH = "https://raw.githubusercontent.com"
LFS = "https://media.githubusercontent.com/media"


# ---- helpers ------------------------------------------------------------------
def rows(name, gz=False):
    opener = (lambda p: gzip.open(p, "rt", encoding="utf-8-sig", newline="")) if gz else \
             (lambda p: open(p, encoding="utf-8-sig", newline=""))
    with opener(RAW / name) as f:
        yield from csv.DictReader(f)


def clean(s, limit=None):
    if s is None:
        return None
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(s)))
    s = re.sub(r"\s+", " ", s).strip()
    return (s[:limit] if limit else s) or None


def num(s):
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def years(text):
    """A rough (from, to) range from a date as written: 'ca. 1830–32', '1880s', '12th century'."""
    t = (text or "").lower()
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)[\s-]*(?:century|c\.)", t)
    if m:
        c = int(m.group(1))
        bce = "b.c" in t or "bce" in t
        return ((-(c * 100), -(c - 1) * 100) if bce else ((c - 1) * 100, c * 100 - 1))
    ys = [int(y) for y in re.findall(r"(?<!\d)(\d{3,4})(?!\d)", t)]
    if not ys:
        return None, None
    return ys[0], max(ys) if max(ys) >= ys[0] else ys[0]


def flag(s):
    return 1 if str(s).strip().lower() in ("true", "1", "yes", "y") else 0


def rec(**kw):
    base = dict(uid=None, museum=None, object_id=None, title=None, artist=None, artist_bio=None, date=None,
                year_from=None, year_to=None, culture=None, kind=None, medium=None, department=None, tags=None,
                description=None, public_domain=None, highlight=0, image_url=None, iiif=None, image_w=None,
                image_h=None, page_url=None, credit=None)
    base.update(kw)
    if base["year_from"] is None and base["date"]:
        base["year_from"], base["year_to"] = years(base["date"])
    return base


# ---- The Met ------------------------------------------------------------------
def met():
    for r in rows("met.csv"):
        place = ", ".join(x for x in (r["Culture"], r["Country"], r["Region"], r["City"]) if x) or r["Artist Nationality"]
        yield rec(uid=f"met:{r['Object ID']}", museum="met", object_id=r["Object ID"], title=clean(r["Title"].replace("|", " / ")),
                  artist=clean(r["Artist Display Name"].replace("|", "; ")),
                  artist_bio=clean(r["Artist Display Bio"].replace("|", "; ")), date=clean(r["Object Date"]),
                  year_from=num(r["Object Begin Date"]), year_to=num(r["Object End Date"]),
                  culture=clean(place.replace("|", "; ")), kind=clean(r["Classification"] or r["Object Name"]),
                  medium=clean(r["Medium"]), department=clean(r["Department"]),
                  tags=clean(r["Tags"].replace("|", ", ")),
                  description=clean(" ".join(x for x in (r["Object Name"], r["Period"], r["Dynasty"], r["Portfolio"]) if x)),
                  public_domain=flag(r["Is Public Domain"]),
                  highlight=1 if flag(r["Is Highlight"]) or flag(r["Is Timeline Work"]) else 0,
                  page_url=r["Link Resource"] or f"https://www.metmuseum.org/art/collection/search/{r['Object ID']}",
                  credit=clean(r["Credit Line"]))


# ---- MoMA ---------------------------------------------------------------------
def moma():
    for r in rows("moma.csv"):
        yield rec(uid=f"moma:{r['ObjectID']}", museum="moma", object_id=r["ObjectID"], title=clean(r["Title"]),
                  artist=clean(r["Artist"]), artist_bio=clean(r["ArtistBio"]), date=clean(r["Date"]),
                  culture=clean(r["Nationality"].replace("(", "").replace(")", "")), kind=clean(r["Classification"]),
                  medium=clean(r["Medium"]), department=clean(r["Department"]),
                  image_url=r["ImageURL"] or None, page_url=r["URL"] or None, credit=clean(r["CreditLine"]))


# ---- Cleveland ----------------------------------------------------------------
def cma():
    for r in rows("cma.csv"):
        desc = " ".join(x for x in (clean(r.get("description")), clean(r.get("did_you_know"))) if x)
        yield rec(uid=f"cma:{r['id']}", museum="cma", object_id=r["id"], title=clean(r["title"]),
                  artist=clean(re.sub(r"\s*\([^)]*\)", "", r["creators"] if r["creators"] not in ("[]", "") else "")),
                  artist_bio=clean(r["creators"]) if r["creators"] != "[]" else None,
                  date=clean(r["creation_date"]), year_from=num(r["creation_date_earliest"]),
                  year_to=num(r["creation_date_latest"]), culture=clean(r["culture"]), kind=clean(r["type"]),
                  medium=clean(r["technique"]), department=clean(r["department"]), description=desc[:3000] or None,
                  public_domain=1 if r["share_license_status"] == "CC0" else 0,
                  image_url=r["image_print"] or r["image_web"] or None, page_url=r["url"] or None,
                  credit=clean(r["creditline"]))


# ---- National Gallery of Art --------------------------------------------------
def nga():
    names = {r["constituentid"]: r for r in rows("nga_constituents.csv")}
    artists = defaultdict(list)
    for r in rows("nga_objects_constituents.csv"):
        if r["roletype"] == "artist" and r["constituentid"] in names:
            artists[r["objectid"]].append((num(r["displayorder"]) or 0, names[r["constituentid"]]))
    images = {}
    for r in rows("nga_published_images.csv"):
        if r["viewtype"] == "primary" and r["depictstmsobjectid"] not in images:
            images[r["depictstmsobjectid"]] = r
    for r in rows("nga_objects.csv"):
        if r["isvirtual"] == "1":
            continue
        oid = r["objectid"]
        people = [c for _, c in sorted(artists.get(oid, []), key=lambda t: t[0])]
        img = images.get(oid)
        iiif = img["iiifurl"] if img else None
        yield rec(uid=f"nga:{oid}", museum="nga", object_id=oid, title=clean(r["title"]),
                  artist=clean(r["attribution"]) or "; ".join(c["forwarddisplayname"] for c in people) or None,
                  artist_bio="; ".join(f"{c['forwarddisplayname']} ({c['nationality']}, {c['displaydate']})"
                                       for c in people) or None,
                  date=clean(r["displaydate"]), year_from=num(r["beginyear"]), year_to=num(r["endyear"]),
                  culture="; ".join(sorted({c["nationality"] for c in people if c["nationality"]})) or None,
                  kind=clean(" / ".join(x for x in (r["classification"], r["subclassification"]) if x)),
                  medium=clean(r["medium"]), description=clean(img["assistivetext"], 2000) if img else None,
                  public_domain=(1 if img["openaccess"] == "1" else 0) if img else None,
                  image_url=f"{iiif}/full/!1600,1600/0/default.jpg" if iiif else None, iiif=iiif,
                  image_w=num(img["width"]) if img else None, image_h=num(img["height"]) if img else None,
                  page_url=f"https://www.nga.gov/collection/art-object-page.{oid}.html", credit=clean(r["creditline"]))


# ---- Smithsonian (art museums only) --------------------------------------------
SI_UNITS = {"saam": "Smithsonian American Art Museum", "npg": "National Portrait Gallery",
            "fsg": "National Museum of Asian Art (Freer|Sackler)", "hmsg": "Hirshhorn Museum and Sculpture Garden",
            "nmafa": "National Museum of African Art", "chndm": "Cooper Hewitt, Smithsonian Design Museum",
            "nmaahc": "National Museum of African American History and Culture",
            "nmai": "National Museum of the American Indian"}
SI = "https://smithsonian-open-access.s3-us-west-2.amazonaws.com/metadata/edan"


def si_fetch(download):
    for unit in SI_UNITS:
        out = RAW / f"si_{unit}.jsonl"
        tmp = RAW / f"si_{unit}.part"
        with open(tmp, "wb") as f:
            for i in range(256):
                download(f"{SI}/{unit}/{i:02x}.txt", f, append=True)
        os.replace(tmp, out)


def _labels(block, label=None):
    return [x.get("content") for x in (block or []) if isinstance(x, dict) and (label is None or x.get("label") == label)]


def si():
    for unit, unit_name in SI_UNITS.items():
        path = RAW / f"si_{unit}.jsonl"
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                c = d.get("content", {})
                ft, ix, dn = c.get("freetext", {}), c.get("indexedStructured", {}), c.get("descriptiveNonRepeating", {})
                rid = dn.get("record_ID") or d.get("id")
                artists = [a for a in (_labels(ft.get("name"), "Artist") or _labels(ft.get("name"), "Designer")
                                       or _labels(ft.get("name"), "Sitter") or _labels(ft.get("name"))) if a]
                dates = _labels(ft.get("date"))
                notes = [n for n in _labels(ft.get("notes")) if n]
                desc = [x.get("content") for x in ft.get("notes", []) if x.get("label") in ("Label", "Description", "Summary", "Brief Description", "Gallery Label")]
                media = ((dn.get("online_media") or {}).get("media") or [])
                img = next((m for m in media if m.get("type") == "Images"), None)
                url = w = h = None
                if img:
                    res = {r.get("label"): r for r in img.get("resources", [])}
                    best = res.get("High-resolution JPEG") or res.get("Screen Image")
                    url = (best or {}).get("url") or img.get("content")
                    w, h = num((best or {}).get("width")), num((best or {}).get("height"))
                yfrom, yto = years(" ".join(dates))
                if yfrom is None and ix.get("date"):
                    ds = sorted(num(re.sub(r"\D", "", x)) or 0 for x in ix["date"])
                    yfrom, yto = (ds[0], ds[-1] + 9) if ds else (None, None)
                yield rec(uid=f"si:{rid}", museum=unit, object_id=rid,
                          title=clean((dn.get("title") or {}).get("content") or d.get("title")),
                          artist=clean("; ".join(artists)), date=clean("; ".join(x for x in dates if x)),
                          year_from=yfrom, year_to=yto,
                          culture=clean("; ".join((ix.get("culture") or []) + (ix.get("place") or [])[:2])),
                          kind=clean("; ".join(_labels(ft.get("objectType")) or ix.get("object_type") or [])),
                          medium=clean("; ".join(_labels(ft.get("physicalDescription"), "Medium"))),
                          department=unit_name, tags=clean(", ".join(ix.get("topic") or [])),
                          description=clean(" ".join(x for x in desc if x), 3000),
                          public_domain=(1 if (img or {}).get("usage", {}).get("access") == "CC0" else 0) if img else None,
                          image_url=url, image_w=w, image_h=h, page_url=dn.get("record_link"),
                          credit=clean("; ".join(_labels(ft.get("creditLine")))))


# ---- Art Institute of Chicago -------------------------------------------------
def aic():
    with open(RAW / "aic.jsonl", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            yield rec(uid=f"aic:{r['id']}", museum="aic", object_id=str(r["id"]), title=clean(r.get("title")),
                      artist=clean(r.get("artist_title")), department=clean(r.get("department_title")),
                      page_url=f"https://www.artic.edu/artworks/{r['id']}")


# ---- Minneapolis Institute of Art ----------------------------------------------
def mia():
    for path in glob.glob(str(RAW / "mia" / "objects" / "*" / "*.json")):
        try:
            r = json.load(open(path, encoding="utf-8"))
        except ValueError:
            continue
        if not isinstance(r, dict) or r.get("id") is None:
            continue
        place = ", ".join(x for x in (r.get("culture"), r.get("country"), r.get("continent")) if x)
        yield rec(uid=f"mia:{r['id']}", museum="mia", object_id=str(r["id"]), title=clean(r.get("title")),
                  artist=clean(r.get("artist")), artist_bio=clean(r.get("life_date")), date=clean(r.get("dated")),
                  culture=clean(place or r.get("nationality")), kind=clean(r.get("classification") or r.get("object_name")),
                  medium=clean(r.get("medium")), department=clean(r.get("department")), tags=clean(r.get("style")),
                  description=clean(" ".join(x for x in (r.get("text"), r.get("description")) if x), 3000),
                  public_domain=1 if r.get("rights_type") == "Public Domain" else 0,
                  image_w=num(r.get("image_width")), image_h=num(r.get("image_height")),
                  page_url=f"https://collections.artsmia.org/art/{r['id']}", credit=clean(r.get("creditline")))


# ---- Whitney ---------------------------------------------------------------------
def whitney():
    for r in rows("whitney.csv"):
        yield rec(uid=f"whitney:{r['id']}", museum="whitney", object_id=r["id"], title=clean(r["title"]),
                  artist=clean(r["artists"]), date=clean(r["display_date"]), kind=clean(r["classification"]),
                  medium=clean(r["medium"]), culture="American",
                  page_url=f"https://whitney.org/collection/works/{r['id']}", credit=clean(r["credit_line"]))


# ---- Williams College Museum of Art -------------------------------------------------
def wcma():
    for r in rows("wcma.csv"):
        yield rec(uid=f"wcma:{r['id']}", museum="wcma", object_id=r["id"], title=clean(r["title"]),
                  artist=clean(r["maker"]), date=clean(r["creation_date"]), year_from=num(r["creation_date_earliest"]),
                  year_to=num(r["creation_date_latest"]), culture=clean(", ".join(x for x in (r["culture"], r["period"]) if x)),
                  kind=clean(r["object_name"] or r["classification"]), medium=clean(r["medium"]),
                  description=clean(r["description"], 3000), credit=clean(r["credit_line"]))


# ---- Walters Art Museum -----------------------------------------------------------
def walters():
    names = {r["id"]: r for r in rows("walters_creators.csv")}
    primary = {}
    for r in rows("walters_media.csv"):
        if r["IsPrimary"] == "1" or r["ObjectID"] not in primary:
            primary[r["ObjectID"]] = r["ImageURL"]
    for r in rows("walters_art.csv"):
        people = [names[i] for i in (r["Creators"] or "").split("|") if i in names]
        desc = clean(re.sub(r"For the latest information about this object.*?</cite>", "", r["Description"] or ""), 3000)
        yield rec(uid=f"walters:{r['ObjectID']}", museum="walters", object_id=r["ObjectID"], title=clean(r["Title"]),
                  artist=clean("; ".join(p["name"] or "" for p in people)),
                  artist_bio=clean("; ".join((p["name"] or "") + (p["date"] or "") for p in people)), date=clean(r["DateText"]),
                  year_from=num(r["DateBeginYear"]), year_to=num(r["DateEndYear"]),
                  culture=clean(", ".join(x for x in (r["Culture"], r["Dynasty"], r["Period"]) if x)),
                  kind=clean(r["ObjectName"] or r["Classification"]), medium=clean(r["Medium"]),
                  tags=clean(", ".join(x for x in (r["Keywords"], r["Style"]) if x)), description=desc,
                  public_domain=1 if primary.get(r["ObjectID"]) else None, image_url=primary.get(r["ObjectID"]),
                  page_url=r["ResourceURL"] or None, credit=clean(r["CreditLine"]))


# ---- Finnish National Gallery ---------------------------------------------------------
def fng():
    def pick(lst, key):
        for x in lst or []:
            if key in x:
                return x[key]
    for r in json.load(open(RAW / "fng.json", encoding="utf-8"))["descriptionSet"]:
        ident = r.get("identifier", [])
        oid = pick(ident, "id")
        if not oid:
            continue
        title = pick(r.get("title"), "en") or pick(r.get("title"), "fi") or pick(r.get("title"), "se")
        desc = pick(r.get("description"), "en") or pick(r.get("description"), "fi")
        creators = [x.get("value") for x in r.get("creator", []) if x.get("value")]
        unit = pick(r.get("publisher"), "unit")
        yield rec(uid=f"fng:{oid}", museum="fng", object_id=oid, title=clean(title), artist=clean("; ".join(creators)),
                  date=clean(pick(r.get("date"), "creation")), kind=clean(pick(r.get("type"), "artwork-class")),
                  medium=clean(pick(r.get("format"), "material")), department=clean(unit), culture="Finnish National Gallery",
                  description=clean(desc, 3000), page_url=pick(ident, "uri"))


# ---- Tate (2014 snapshot) --------------------------------------------------------------
def tate():
    for r in rows("tate.csv"):
        yield rec(uid=f"tate:{r['id']}", museum="tate", object_id=r["accession_number"], title=clean(r["title"]),
                  artist=clean(r["artist"]), date=clean(r["dateText"]), year_from=num(r["year"]), year_to=num(r["year"]),
                  medium=clean(r["medium"]), image_url=(r["thumbnailUrl"] or "").replace("http://", "https://") or None,
                  page_url=(r["url"] or "").replace("http://", "https://") or None, credit=clean(r["creditLine"]))


# ---- M+ (Hong Kong) -----------------------------------------------------------------------
def mplus():
    people = {r["id"]: r for r in rows("mplus_constituents.csv")}

    def jl(s):
        try:
            return json.loads(s) if s else []
        except ValueError:
            return []
    for r in rows("mplus.csv"):
        if r.get("publicAccess") != "true":
            continue
        ids = [str(i) for i in jl(r["constituents"])]
        roles = jl(r["constituentsRole"])
        makers = [people[i]["name"] for i, role in zip(ids, roles) if i in people and role in ("Artist", "Designer", "Maker", "Architect", "Photographer")]
        yield rec(uid=f"mplus:{r['id']}", museum="mplus", object_id=r["objectNumber"], title=clean(r["title"]),
                  artist=clean("; ".join(makers)), date=clean(r["displayDate"]), year_from=num(r["beginDate"]),
                  year_to=num(r["endDate"]) or num(r["beginDate"]), kind=clean(", ".join(jl(r["category"]))),
                  medium=clean(r["medium"]), department=clean(", ".join(jl(r["area"]))),
                  description=clean(" ".join(jl(r["images"])), 2000), culture="M+, Hong Kong",
                  credit=clean(r["creditLine"]))


# ---- Fitzwilliam Museum (Cambridge) ----------------------------------------------------------
def fitz():
    iiif = {}
    for r in rows("fitz_iiif.csv"):
        oid = r.get("objects.id")
        if oid and oid not in iiif and r.get("default"):
            iiif[oid] = r["default"].split("/full/")[0]
    for r in rows("fitz_objects.csv.gz", gz=True):
        oid = r["id"]
        base = iiif.get(oid)
        yield rec(uid=f"fitz:{oid}", museum="fitz", object_id=r["accessionNumber"] or oid,
                  title=clean(r["title"] or r["summaryTitle"]), artist=clean(r["maker"]),
                  date=clean(" – ".join(x for x in (r["fromDate"], r["toDate"]) if x)) or clean(r["period"]),
                  year_from=num(r["fromDate"]), year_to=num(r["toDate"]),
                  culture=clean(", ".join(x for x in (r["period"], r["creationPlace"]) if x)),
                  kind=clean(r["primaryCategory"] or r["summaryTitle"]), department=clean(r["department"]),
                  description=clean(" ".join(x for x in (r["description"], r["note"]) if x), 3000),
                  iiif=base, image_url=f"{base}/full/!1600,1600/0/default.jpg" if base else (r["largeImage"] or None),
                  page_url=r["URI"] or None)


# ---- Art Institute of Chicago, full dump (replaces the light file when it can be fetched) -------
def aic_fetch(download):
    try:
        download("https://artic-api-data.s3.amazonaws.com/artic-api-data.tar.bz2", RAW / "aic_dump.tar.bz2")
    except Exception as e:  # noqa: BLE001
        print(f"    full Chicago dump unavailable ({e}); using the light file", flush=True)
    download(f"{GH}/art-institute-of-chicago/api-data/main/getting-started/allArtworks.jsonl", RAW / "aic.jsonl")


def aic_full():
    dump = RAW / "aic_dump.tar.bz2"
    if not dump.exists():
        yield from aic()
        return
    with tarfile.open(dump, "r|bz2") as tar:
        for m in tar:
            if not (m.isfile() and "/artworks/" in m.name and m.name.endswith(".json")):
                continue
            try:
                d = json.load(tar.extractfile(m))
            except ValueError:
                continue
            d = d.get("data", d) if isinstance(d, dict) else None
            if not isinstance(d, dict) or d.get("id") is None:
                continue
            iid = d.get("image_id")
            iiif = f"https://www.artic.edu/iiif/2/{iid}" if iid else None
            alt = ((d.get("thumbnail") or {}).get("alt_text")) if isinstance(d.get("thumbnail"), dict) else None
            desc = " ".join(x for x in (clean(d.get("short_description")), clean(d.get("description")), clean(alt)) if x)
            tags = [*(d.get("subject_titles") or []), *(d.get("style_titles") or []), *(d.get("theme_titles") or [])]
            yield rec(uid=f"aic:{d['id']}", museum="aic", object_id=str(d.get("main_reference_number") or d["id"]),
                      title=clean(d.get("title")), artist=clean((d.get("artist_title") or "")),
                      artist_bio=clean(d.get("artist_display")), date=clean(d.get("date_display")),
                      year_from=num(d.get("date_start")), year_to=num(d.get("date_end")),
                      culture=clean(d.get("place_of_origin")),
                      kind=clean(d.get("artwork_type_title") or d.get("classification_title")),
                      medium=clean(d.get("medium_display")), department=clean(d.get("department_title")),
                      tags=clean(", ".join(t for t in tags if t)), description=desc[:3000] or None,
                      public_domain=1 if d.get("is_public_domain") else 0, highlight=1 if d.get("is_boosted") else 0,
                      iiif=iiif, image_url=f"{iiif}/full/843,/0/default.jpg" if iiif else None,
                      page_url=f"https://www.artic.edu/artworks/{d['id']}", credit=clean(d.get("credit_line")))


# ---- Rijksmuseum (2020 open-data snapshot) ----------------------------------------------------
RIJKS_KINDS = {"prent": "print", "foto": "photograph", "tekening": "drawing", "schetsboekblad": "sketchbook page",
               "fotomechanische afdruk": "photomechanical print", "ex libris": "bookplate", "stereofoto": "stereograph",
               "modeprent": "fashion print", "albumblad": "album leaf", "schilderij": "painting", "boek": "book",
               "beeldhouwwerk": "sculpture", "munt": "coin", "penning": "medal", "kaart": "map", "prentbriefkaart": "postcard",
               "miniatuur": "miniature", "meubel": "furniture", "textiel": "textile", "vaas": "vase", "schotel": "dish",
               "bord": "plate", "tegel": "tile", "sieraad": "jewellery", "kostuum": "costume", "affiche": "poster",
               "aquarel": "watercolour", "pastel": "pastel", "glas": "glass", "beker": "cup", "kom": "bowl"}


def rijks():
    import zipfile
    with zipfile.ZipFile(RAW / "rijks_csv.zip") as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        with z.open(name) as raw:
            import io
            for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")):
                inv = r.get("objectInventoryNumber")
                if not inv:
                    continue
                dutch = (r.get("objectType[1]") or "").strip()
                img = (r.get("objectImage") or "").strip()
                if img.endswith("=s0"):
                    img = img[:-3] + "=s2400"
                creator = (r.get("objectCreator[1]") or "").strip()
                yield rec(uid=f"rijks:{inv}", museum="rijks", object_id=inv, title=clean(r.get("objectTitle[1]")),
                          artist=None if creator in ("", "anonymous") else clean(creator),
                          date=clean(r.get("objectCreationDate[1]")), culture="Netherlands",
                          kind=RIJKS_KINDS.get(dutch, dutch) or None, tags=clean(dutch),
                          public_domain=1 if img else None, image_url=img or None,
                          page_url=(r.get("objectPersistentIdentifier") or "").replace("http://", "https://") or None)


# ---- New York Public Library (public-domain release) ---------------------------------------------
def nypl():
    for i in (1, 2, 3, 4):
        path = RAW / f"nypl_{i}.ndjson"
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                makers = [c.get("contributorName") for c in d.get("contributor") or [] if c.get("contributorName")]
                notes = [n.get("text") for n in d.get("note") or [] if n.get("type") != "citation/reference" and n.get("text")]
                subj = [s.get("text") for k in ("subjectTopical", "subjectName", "subjectGeographic", "subjectTemporal")
                        for s in d.get(k) or [] if s.get("text")]
                caps = d.get("captures") or []

                def txt(v):
                    return [x.get("text") or x.get("title") or "" if isinstance(x, dict) else str(x) for x in (v or [])]
                yield rec(uid=f"nypl:{d['UUID']}", museum="nypl", object_id=d["UUID"], title=clean(d.get("title")),
                          artist=clean("; ".join(makers[:3])), date=clean(", ".join(t for t in txt(d.get("date")) if t)),
                          year_from=num(d.get("dateStart")), year_to=num(d.get("dateEnd")) or num(d.get("dateStart")),
                          kind=clean(", ".join(t for t in txt(d.get("genre")) + txt(d.get("resourceType")) if t)[:120]),
                          medium=clean(", ".join(t for t in txt(d.get("physicalDescriptionForm")) if t)),
                          department=clean(d.get("collectionTitle")), tags=clean(", ".join(subj)[:1500]),
                          description=clean(" ".join(t for t in txt(d.get("description")) + notes if t), 3000),
                          public_domain=1, image_url=caps[0].replace("http://", "https://") if caps else None,
                          page_url=(d.get("digitalCollectionsURL") or "").replace("http://", "https://") or None)


# ---- SMK, National Gallery of Denmark (open API) ------------------------------------------------------
def smk_fetch(download):
    out = RAW / "smk.jsonl"
    tmp = RAW / "smk.part"
    offset, rows, total = 0, 2000, None
    with open(tmp, "w", encoding="utf-8") as f:
        while total is None or offset < total:
            url = f"https://api.smk.dk/api/v1/art/search/?keys=*&offset={offset}&rows={rows}&lang=en"
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "art-index"}), timeout=180) as r:
                        page = json.load(r)
                    break
                except Exception as e:  # noqa: BLE001
                    if attempt == 3:
                        raise
                    print(f"    smk retry {offset}: {e}", flush=True)
                    time.sleep(10)
            total = page.get("found", 0)
            items = page.get("items") or []
            if not items:
                print(f"    smk stopped at offset {offset} of {total}", flush=True)
                break
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
            offset += len(items)
            time.sleep(0.3)
    os.replace(tmp, out)


def smk():
    with open(RAW / "smk.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            titles = d.get("titles") or []
            title = next((t.get("title") for t in titles if t.get("language") == "engelsk"), None) or \
                (titles[0].get("title") if titles else None)
            makers = [p.get("creator") for p in d.get("production") or [] if p.get("creator")]
            dates = d.get("production_date") or []
            yfrom = num((dates[0].get("start") or "")[:4]) if dates else None
            yto = num((dates[0].get("end") or "")[:4]) if dates else None
            iiif = d.get("image_iiif_id")
            yield rec(uid=f"smk:{d.get('object_number')}", museum="smk", object_id=d.get("object_number"),
                      title=clean(title), artist=clean("; ".join(makers)),
                      date=clean(dates[0].get("period")) if dates else None, year_from=yfrom, year_to=yto,
                      culture=clean("; ".join(p.get("creator_nationality") or "" for p in d.get("production") or [] if p.get("creator_nationality"))),
                      kind=clean(", ".join(o.get("name") for o in d.get("object_names") or [] if o.get("name"))),
                      medium=clean(", ".join(d.get("techniques") or [])),
                      public_domain=1 if d.get("public_domain") else 0,
                      iiif=iiif, image_url=d.get("image_thumbnail") if d.get("has_image") else None,
                      image_w=num(d.get("image_width")), image_h=num(d.get("image_height")),
                      page_url=d.get("frontend_url"), credit="SMK, National Gallery of Denmark")


# ---- Victoria and Albert Museum (open API, works with images) ---------------------------------------
# ---- Slow, page-by-page sources (V&A, Library of Congress) -----------------------------------------
# Each run reads as many "slices" (stretches of years) as it can before DEADLINE, appends what it read
# to data/raw/<id>.jsonl and records finished slices in data/raw/<id>.progress.json. The next run picks
# up where this one stopped. When every slice is done it writes <id>.complete.
# A run stops here so its job ends inside GitHub's six-hour limit.
DEADLINE = time.time() + float(os.environ.get("ART_INDEX_FETCH_HOURS", "5.5")) * 3600


def _slice_key(sl):
    return "all" if sl is None else f"{sl[0]}/{sl[1]}"


def _load_progress(name):
    p = RAW / f"{name}.progress.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _merge_parts(name, parts, key):
    """Append each part file's records to <name>.jsonl, skipping ones already there."""
    out, seen = RAW / f"{name}.jsonl", set()
    if out.exists():
        with open(out, encoding="utf-8") as f:
            for line in f:
                seen.add(json.loads(line).get(key))
    with open(out, "a", encoding="utf-8") as f:
        for part in parts:
            if not part.exists():
                continue
            with open(part, encoding="utf-8") as pf:
                for line in pf:
                    k = json.loads(line).get(key)
                    if k in seen:
                        continue
                    seen.add(k)
                    f.write(line)
            part.unlink()
    return len(seen)


def _run_slices(name, plan, read_slice, key, workers):
    """Read the plan's unfinished slices side by side, then merge and save progress."""
    from concurrent.futures import ThreadPoolExecutor

    prog = _load_progress(name)
    done = set(prog.get("done", []))
    todo = [(i, sl) for i, sl in enumerate(plan) if _slice_key(sl) not in done]
    print(f"    {name}: {len(plan)} slices, {len(done)} already done, {len(todo)} to read", flush=True)
    gaps = []

    def run(job):
        i, sl = job
        finished = read_slice(sl, RAW / f"{name}.part{i}", gaps)
        return _slice_key(sl) if finished else None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for k in pool.map(run, todo):
            if k:
                done.add(k)
    n = _merge_parts(name, [RAW / f"{name}.part{i}" for i, _ in todo], key)
    if gaps:
        print(f"    {name}: {len(gaps)} pages refused by the server: {gaps[:20]}", flush=True)
    complete = len(done) >= len(plan)
    if complete:
        (RAW / f"{name}.progress.json").unlink(missing_ok=True)
        (RAW / f"{name}.complete").write_text(time.strftime("%Y-%m-%d"))
    else:
        (RAW / f"{name}.progress.json").write_text(json.dumps(
            {"plan": plan, "done": sorted(done), "updated": time.strftime("%Y-%m-%d")}))
    print(f"    {name}: {n:,} records, {len(done)} of {len(plan)} slices done"
          f"{'' if complete else ' (to be continued next run)'}", flush=True)


VAM = "https://api.vam.ac.uk/v2/objects/search"


def _vam_get(params):
    url = VAM + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "art-index (github.com/arnavgo1998/art-index)"}),
                                        timeout=120) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if attempt == 4:
                print(f"    vam gave up on {params}: {e}", flush=True)
                return None
            time.sleep(5 * (attempt + 1))


def vam_fetch(download):
    """The API serves at most 10,000 results per question, so split by year until each slice fits,
    then read six slices side by side. Resumes from data/raw/vam.progress.json."""
    base = {"images_exist": 1, "page_size": 100}

    def count(lo, hi):
        d = _vam_get({**base, "page_size": 1, "year_made_from": lo, "year_made_to": hi})
        return ((d or {}).get("info") or {}).get("record_count", 0)

    def slices(lo, hi):
        n = count(lo, hi)
        if n == 0:
            return []
        if n <= 10000 or lo >= hi:
            return [[lo, hi, n]]
        mid = (lo + hi) // 2
        return slices(lo, mid) + slices(mid + 1, hi)

    def read_slice(sl, part, gaps):
        lo, hi, n = sl
        with open(part, "w", encoding="utf-8") as f:
            for page in range(1, min(100, (n + 99) // 100) + 1):
                if time.time() > DEADLINE:
                    return False
                data = _vam_get({**base, "year_made_from": lo, "year_made_to": hi, "page": page})
                if data is None:
                    gaps.append((lo, hi, page))
                    continue
                for it in data.get("records") or []:
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
                time.sleep(0.2)
        return True

    plan = _load_progress("vam").get("plan") or slices(-3000, 2030)
    _run_slices("vam", plan, read_slice, "systemNumber", workers=6)


def vam():
    with open(RAW / "vam.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            sn = d.get("systemNumber")
            maker = (d.get("_primaryMaker") or {}).get("name")
            imgs = d.get("_images") or {}
            iiif = (imgs.get("_iiif_image_base_url") or "").rstrip("/") or None
            yield rec(uid=f"vam:{sn}", museum="vam", object_id=d.get("accessionNumber") or sn,
                      title=clean(d.get("_primaryTitle")) or clean(d.get("objectType")),
                      artist=None if (maker or "").lower() in ("", "unknown") else clean(maker),
                      date=clean(d.get("_primaryDate")), culture=clean(d.get("_primaryPlace")),
                      kind=clean(d.get("objectType")), iiif=iiif,
                      image_url=f"{iiif}/full/!1600,1600/0/default.jpg" if iiif else imgs.get("_primary_thumbnail"),
                      page_url=f"https://collections.vam.ac.uk/item/{sn}/", credit="Victoria and Albert Museum, London")


# ---- Library of Congress (photos, prints and drawings, open API) ---------------------------------------
LOC = "https://www.loc.gov/photos/"


def _loc_get(params):
    url = LOC + "?" + urllib.parse.urlencode({"fo": "json", "fa": "online-format:image", "at": "results,pagination", **params})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "art-index (github.com/arnavgo1998/art-index)"}),
                                        timeout=240) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if attempt == 4:
                print(f"    loc gave up on {params}: {e}", flush=True)
                return None
            time.sleep(20 * (attempt + 1))


def loc_fetch(download):
    """The API answers at most 100,000 results per question, so ask one stretch of years at a time
    (plus one undated pass), four questions side by side. Resumes from data/raw/loc.progress.json."""
    def count(lo, hi):
        d = _loc_get({"c": 1, "dates": f"{lo}/{hi}"})
        return ((d or {}).get("pagination") or {}).get("of", 0)

    def slices(lo, hi):
        n = count(lo, hi)
        if n == 0:
            return []
        if n <= 95000 or lo >= hi:
            return [[lo, hi]]
        mid = (lo + hi) // 2
        return slices(lo, mid) + slices(mid + 1, hi)

    def read_slice(sl, part, gaps):
        misses = 0
        with open(part, "w", encoding="utf-8") as f:
            for page in range(1, 101):
                if time.time() > DEADLINE:
                    return False
                params = {"c": 1000, "sp": page}
                if sl:
                    params["dates"] = f"{sl[0]}/{sl[1]}"
                data = _loc_get(params)
                if data is None:
                    # The server sometimes refuses a page outright; skip it, note the gap, carry on.
                    gaps.append((_slice_key(sl), page))
                    misses += 1
                    if misses >= 3:
                        return True
                    continue
                misses = 0
                if not data.get("results"):
                    return True
                for it in data["results"]:
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
                if not (data.get("pagination") or {}).get("next"):
                    return True
                time.sleep(3)
        return True

    plan = _load_progress("loc").get("plan") or ([None] + slices(1400, 2030))
    _run_slices("loc", plan, read_slice, "id", workers=4)


def loc():
    with open(RAW / "loc.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            url = d.get("url") or d.get("id") or ""
            imgs = d.get("image_url") or []
            big = next((u for u in reversed(imgs) if u), None)
            item = d.get("item") or {}
            restricted = d.get("access_restricted")
            yield rec(uid=f"loc:{url.rstrip('/').split('/')[-1]}", museum="loc", object_id=url.rstrip("/").split("/")[-1],
                      title=clean(d.get("title")), artist=clean("; ".join((d.get("contributor") or [])[:3])),
                      date=clean(d.get("date")), kind=clean(", ".join(d.get("original_format") or [])),
                      medium=clean("; ".join(item.get("medium") or [])) if isinstance(item.get("medium"), list) else clean(item.get("medium")),
                      department=clean(", ".join((d.get("partof") or [])[:2])) if isinstance(d.get("partof"), list) else None,
                      tags=clean(", ".join(d.get("subject") or [])[:1500]),
                      description=clean(" ".join(d.get("description") or []), 3000) if isinstance(d.get("description"), list) else clean(d.get("description"), 3000),
                      public_domain=None, image_url=(big.split("#")[0] if big else None),
                      page_url=url or None, credit="Library of Congress, Prints and Photographs Division")


# ---- Wikidata: paintings with a picture, from collections worldwide ---------------------------------------
WD_QUERY = """
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?item ?title ?creator ?inception ?collection ?country ?image WHERE {
  ?item wdt:P31 wd:Q3305213 ; wdt:P18 ?image .
  OPTIONAL { ?item rdfs:label ?title FILTER (LANG(?title) = "en") }
  OPTIONAL { ?item wdt:P170 ?c . ?c rdfs:label ?creator FILTER (LANG(?creator) = "en") }
  OPTIONAL { ?item wdt:P571 ?inception }
  OPTIONAL { ?item wdt:P195 ?col . ?col rdfs:label ?collection FILTER (LANG(?collection) = "en") }
  OPTIONAL { ?item wdt:P17 ?cn . ?cn rdfs:label ?country FILTER (LANG(?country) = "en") }
}"""
# Collections already in art-index from the museums' own data: skip their Wikidata copies.
WD_SKIP = ("Metropolitan Museum of Art", "National Gallery of Art", "Art Institute of Chicago", "Cleveland Museum of Art",
           "Rijksmuseum", "Museum of Modern Art", "Tate", "National Gallery of Denmark", "Statens Museum for Kunst",
           "Walters Art Museum", "Minneapolis Institute of Art", "Fitzwilliam Museum", "Whitney Museum",
           "Smithsonian American Art Museum", "Freer Gallery", "Hirshhorn", "Victoria and Albert Museum",
           "Ateneum", "Finnish National Gallery", "Sinebrychoff", "Kiasma", "Williams College Museum of Art",
           "Cooper Hewitt", "New York Public Library")


def wikidata_fetch(download):
    q = urllib.parse.urlencode({"query": WD_QUERY})
    urls = [f"https://qlever.cs.uni-freiburg.de/api/wikidata?{q}", f"https://query.wikidata.org/sparql?{q}"] * 3
    for n, url in enumerate(urls):
        if n >= 2:
            time.sleep(60 * (n - 1))
        try:
            req = urllib.request.Request(url, headers={"Accept": "text/tab-separated-values", "User-Agent": "art-index (github.com/arnavgo1998/art-index)"})
            with urllib.request.urlopen(req, timeout=1800) as r, open(RAW / "wikidata.part", "wb") as f:
                import shutil
                shutil.copyfileobj(r, f, 1 << 20)
            os.replace(RAW / "wikidata.part", RAW / "wikidata.tsv")
            return
        except Exception as e:  # noqa: BLE001
            print(f"    wikidata endpoint failed ({url[:40]}…): {e}", flush=True)
    raise RuntimeError("no Wikidata endpoint answered")


def _wd(v):
    v = (v or "").strip()
    if v.startswith("<") and v.endswith(">"):
        return v[1:-1]
    m = re.match(r'^"(.*)"(?:@[\w-]+|\^\^<[^>]+>)?$', v, re.S)
    return (m.group(1) if m else v).replace('\\"', '"')


def wikidata():
    items = {}
    with open(RAW / "wikidata.tsv", encoding="utf-8") as f:
        header = [h.strip().lstrip("?") for h in f.readline().rstrip("\n").split("\t")]
        for line in f:
            row = dict(zip(header, (_wd(x) for x in line.rstrip("\n").split("\t"))))
            qid = row.get("item", "").rsplit("/", 1)[-1]
            if not qid:
                continue
            it = items.setdefault(qid, {"title": row.get("title"), "creators": set(), "cols": set(), "countries": set(),
                                        "date": row.get("inception"), "image": row.get("image")})
            for k, field in (("creators", "creator"), ("cols", "collection"), ("countries", "country")):
                if row.get(field):
                    it[k].add(row[field])
    for qid, it in items.items():
        if any(s.lower() in c.lower() for c in it["cols"] for s in WD_SKIP):
            continue
        img = it["image"] or ""
        if "Special:FilePath/" in img:
            img = img.replace("http://", "https://") + "?width=1600"
        m = re.match(r"\s*([+-]?\d{1,4})-", it["date"] or "")
        year = int(m.group(1)) if m else None
        yield rec(uid=f"wikidata:{qid}", museum="wikidata", object_id=qid, title=clean(it["title"]),
                  artist=clean("; ".join(sorted(it["creators"]))), date=str(year) if year else None,
                  year_from=year, year_to=year, culture=clean("; ".join(sorted(it["countries"]))), kind="painting",
                  department=clean("; ".join(sorted(it["cols"]))), image_url=img or None,
                  page_url=f"https://www.wikidata.org/wiki/{qid}",
                  credit=clean("; ".join(sorted(it["cols"]))) or "Wikidata / Wikimedia Commons")


# ---- Museum Data Service (UK): many UK museums through one extract API --------------------------------
# MDS_TOKEN (a repository secret) is the resumption token for a saved search on museumdata.uk; ours is
# "Images potentially available: Online". Only records with a picture link are kept.
MDS = "https://api.museumdata.uk/api/v1/extract"
CODE_NAMES = {}          # museum code -> name, for codes a single source creates (filled while parsing)
MDS_SKIP = {"Fitzwilliam Museum"}            # already in art-index from its own data
MDS_CODES = {"Victoria and Albert Museum": "vam"}   # merge with the V&A's own data (same uids)
_IMG = re.compile(r"\.(jpe?g|png|tiff?|gif|webp)(\?|$)|/iiif/|default\.jpg|framemark|/media/|/images?/", re.I)


def _mds_flat(rec):
    """Boil an MDS record (nested 'data units') down to the fields art-index uses."""
    out = collections.defaultdict(list)

    def walk(units):
        for u in units or []:
            t = (u.get("type") or "").split("/")[-1]
            v = u.get("value")
            if isinstance(v, str) and v.strip():
                out[t].append(v.strip())
            walk(u.get("units"))
    walk((rec.get("@document") or {}).get("units"))
    adm = rec.get("@admin") or {}
    links = [v for vals in out.values() for v in vals if v.startswith("http")]
    images = [v for v in out.get("current_reproduction_location", []) if _IMG.search(v)] or \
        [v for v in links if _IMG.search(v)]
    pages = [v for v in links if v not in images and "creativecommons" not in v and "licen" not in v.lower()]
    pick = lambda k, n=3: "; ".join(dict.fromkeys(out.get(k, [])[:n])) or None
    return {
        "uid": adm.get("uid"), "id": adm.get("id"), "org": (adm.get("data_source") or {}).get("organisation"),
        "licence": pick("license", 1), "title": pick("title", 1), "name": pick("object_name"),
        "person": pick("object_production_person") or pick("object_production_organisation"),
        "date": pick("object_production_date", 1) or pick("period", 1),
        "earliest": pick("date_earliest_single", 1), "latest": pick("date_latest", 1),
        "place": pick("object_production_place"), "material": pick("material", 4), "technique": pick("technique", 3),
        "style": pick("style", 2), "dept": pick("responsible_department_section", 1),
        "concepts": "; ".join(dict.fromkeys(out.get("content_concept", []) + out.get("associated_concept", [])))[:1200] or None,
        "desc": " ".join(dict.fromkeys(out.get("brief_description", []) + out.get("physical_description", [])
                                       + out.get("content_description", [])))[:3000] or None,
        "text": " ".join(v for v in out.get("text", []) if not v.startswith("http"))[:3000] or None,
        "image": images[0] if images else None, "page": pages[0] if pages else None,
        "credit": pick("credit_line", 1),
    }


def mds_fetch(download):
    tok = os.environ.get("MDS_TOKEN", "").strip()
    if not tok:
        raise RuntimeError("MDS_TOKEN is not set (a repository secret)")
    url = MDS + "?" + urllib.parse.urlencode({"resume": tok})
    part, kept, seen, late = RAW / "mds.part", 0, 0, False
    with open(part, "w", encoding="utf-8") as f:
        while url:
            if time.time() > DEADLINE:
                late = True
                break
            d = None
            for attempt in range(6):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "art-index (github.com/arnavgo1998/art-index)"})
                    with urllib.request.urlopen(req, timeout=180) as r:
                        d = json.load(r)
                    break
                except Exception as e:  # noqa: BLE001
                    if attempt == 5:
                        raise
                    print(f"    mds retry: {e}", flush=True)
                    time.sleep(15 * (attempt + 1))
            for rec in d.get("data") or []:
                seen += 1
                flat = _mds_flat(rec)
                if flat["image"] and flat["org"] not in MDS_SKIP:
                    f.write(json.dumps(flat, ensure_ascii=False) + "\n")
                    kept += 1
            if seen % 50000 < 100:
                print(f"    mds: {seen:,} read, {kept:,} kept, {(d.get('stats') or {}).get('remaining')} left", flush=True)
            url = d.get("next_url") if d.get("has_next") and d.get("data") else None
    part.replace(RAW / "mds.jsonl")
    if late:
        # No bookmark is saved (it would be a credential in a public release); the next run starts over.
        (RAW / "mds.progress.json").write_text(json.dumps({"restart": True}))
    else:
        (RAW / "mds.complete").write_text(time.strftime("%Y-%m-%d"))
    print(f"    mds: {seen:,} records read, {kept:,} with pictures kept{' (time limit)' if late else ''}", flush=True)


def _slug(name):
    words = re.sub(r"[^a-z0-9 ]", "", (name or "").lower().replace("&", "and")).split()
    words = [w for w in words if w not in ("the", "of", "and", "museum", "museums")] or words
    return "uk-" + "-".join(words[:3])[:24]


def mds():
    with open(RAW / "mds.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            org = d.get("org") or "UK museum"
            code = MDS_CODES.get(org) or _slug(org)
            CODE_NAMES.setdefault(code, org)
            oid = d.get("id") or d.get("uid")
            m = re.search(r"collections\.vam\.ac\.uk/item/(O\d+)", d.get("page") or "")
            if code == "vam" and m:
                oid = m.group(1)
            img, iiif = d.get("image"), None
            mm = re.match(r"(.+?)/full/[^/]+/[^/]+/default\.(jpg|png)", img or "")
            if mm:
                iiif = mm.group(1)
                img = f"{iiif}/full/!1600,1600/0/default.jpg"
            year = lambda v: num(re.search(r"\d{3,4}", v).group(0)) if v and re.search(r"\d{3,4}", v) else None
            y0, y1 = year(d.get("earliest")), year(d.get("latest"))
            r = rec(uid=f"{code}:{oid}", museum=code, object_id=str(oid), title=clean(d.get("title")) or clean(d.get("name")),
                    artist=clean(d.get("person")), date=clean(d.get("date")) or (str(y0) if y0 else None),
                    culture=clean(d.get("place")), kind=clean(d.get("name")),
                    medium=clean("; ".join(x for x in (d.get("material"), d.get("technique")) if x)),
                    department=clean(d.get("dept")), tags=clean("; ".join(x for x in (d.get("style"), d.get("concepts")) if x)),
                    description=clean(" ".join(x for x in (d.get("desc"), d.get("text")) if x), 3000),
                    iiif=iiif, image_url=img, page_url=d.get("page") or f"https://museumdata.uk/objects/{d.get('uid')}",
                    credit=clean(d.get("credit")) or f"{org}, via the Museum Data Service ({d.get('licence') or 'see record'})")
            if y0:
                r["year_from"], r["year_to"] = y0, y1 or y0
            yield r


# ---- registry -------------------------------------------------------------------------------
SOURCES = [
    dict(id="met", name="The Metropolitan Museum of Art", city="New York", repo="metmuseum/openaccess",
         files={"met.csv": f"{LFS}/metmuseum/openaccess/master/MetObjects.csv"}, parse=met,
         images="One lookup per object via the Met's API (primaryImage); CC0 for public-domain works."),
    dict(id="moma", name="The Museum of Modern Art", city="New York", repo="MuseumofModernArt/collection",
         files={"moma.csv": f"{LFS}/MuseumofModernArt/collection/main/Artworks.csv"}, parse=moma,
         images="Direct links in the data; most works are in copyright."),
    dict(id="nga", name="National Gallery of Art", city="Washington", repo="NationalGalleryOfArt/opendata",
         files={f"nga_{n}.csv": f"{GH}/NationalGalleryOfArt/opendata/main/data/{n}.csv"
                for n in ("objects", "published_images", "objects_constituents", "constituents")}, parse=nga,
         images="IIIF links in the data: any size; open-access works are CC0."),
    dict(id="cma", name="The Cleveland Museum of Art", city="Cleveland", repo="ClevelandMuseumArt/openaccess",
         files={"cma.csv": f"{LFS}/ClevelandMuseumArt/openaccess/master/data.csv"}, parse=cma,
         images="Direct links in the data; CC0 works marked."),
    dict(id="si", name="Smithsonian Institution (eight art museums)", city="Washington", repo="Smithsonian/OpenAccess",
         fetch=si_fetch, parse=si,
         images="Direct links in the data (ids.si.edu); CC0 where marked."),
    dict(id="aic", name="Art Institute of Chicago", city="Chicago", repo="art-institute-of-chicago/api-data",
         fetch=aic_fetch, parse=aic_full,
         images="IIIF links from the nightly full dump; public-domain works are CC0. Descriptions are CC BY."),
    dict(id="mia", name="Minneapolis Institute of Art", city="Minneapolis", repo="artsmia/collection",
         git="https://github.com/artsmia/collection", parse=mia, images="Not in the data; see the object page."),
    dict(id="whitney", name="Whitney Museum of American Art", city="New York", repo="whitneymuseum/open-access",
         files={"whitney.csv": f"{GH}/whitneymuseum/open-access/main/artworks.csv"}, parse=whitney,
         images="Not in the data; mostly in copyright."),
    dict(id="walters", name="The Walters Art Museum", city="Baltimore", repo="WaltersArtMuseum/api-thewalters-org",
         files={f"walters_{n}.csv": f"{GH}/WaltersArtMuseum/api-thewalters-org/main/{n}.csv"
                for n in ("art", "media", "creators")}, parse=walters, images="Direct links in the data; CC0."),
    dict(id="wcma", name="Williams College Museum of Art", city="Williamstown", repo="wcmaart/collection",
         files={"wcma.csv": f"{GH}/wcmaart/collection/master/wcma-collection.csv"}, parse=wcma,
         images="Not in the data."),
    dict(id="fng", name="Finnish National Gallery", city="Helsinki", repo="hugovk/finnishnationalgallery",
         files={"fng.json": f"{GH}/hugovk/finnishnationalgallery/master/fng-data-dc.json"}, parse=fng,
         images="Not in the data. (A community mirror of the gallery's open data.)"),
    dict(id="tate", name="Tate", city="London", repo="tategallery/collection",
         files={"tate.csv": f"{GH}/tategallery/collection/master/artwork_data.csv"}, parse=tate,
         images="Thumbnail links in the data (CC BY-NC-ND). The dataset is a 2014 snapshot."),
    dict(id="mplus", name="M+", city="Hong Kong", repo="mplusmuseum/collection-data",
         files={"mplus.csv": f"{GH}/mplusmuseum/collection-data/master/objects.csv",
                "mplus_constituents.csv": f"{GH}/mplusmuseum/collection-data/master/constituents.csv"}, parse=mplus,
         images="Not in the data; image descriptions are, and are searchable."),
    dict(id="fitz", name="The Fitzwilliam Museum", city="Cambridge", repo="FitzwilliamMuseum/fitz-collection-raw-data",
         files={"fitz_objects.csv.gz": f"{GH}/FitzwilliamMuseum/fitz-collection-raw-data/main/csv/objects.csv.gz",
                "fitz_iiif.csv": f"{GH}/FitzwilliamMuseum/fitz-collection-raw-data/main/csv/iiif.csv"}, parse=fitz,
         images="IIIF links in the data; non-commercial use."),
    dict(id="rijks", name="Rijksmuseum", city="Amsterdam", repo="Rijksmuseum/rijksmuseum.github.io",
         files={"rijks_csv.zip": "https://github.com/Rijksmuseum/rijksmuseum.github.io/releases/download/1.0.0/202001-rma-csv-collection.zip"},
         parse=rijks, images="Direct links in the data (2020 open-data snapshot); public domain."),
    dict(id="nypl", name="The New York Public Library", city="New York", repo="NYPL-publicdomain/data-and-utilities",
         files={f"nypl_{i}.ndjson": f"{GH}/NYPL-publicdomain/data-and-utilities/master/items/pd_items_{i}.ndjson" for i in (1, 2, 3, 4)},
         parse=nypl, images="Direct links in the data; all public domain (the 2016 release)."),
    dict(id="smk", name="SMK, National Gallery of Denmark", city="Copenhagen", repo="api.smk.dk",
         fetch=smk_fetch, parse=smk, images="IIIF links in the data; public-domain works are free to use."),
    dict(id="vam", name="Victoria and Albert Museum", city="London", repo="api.vam.ac.uk",
         fetch=vam_fetch, parse=vam, images="IIIF links in the data; non-commercial use (works with images only)."),
    dict(id="loc", name="Library of Congress, Prints and Photographs", city="Washington", repo="loc.gov/photos",
         fetch=loc_fetch, parse=loc, images="Direct links in the data; most items have no known restrictions."),
    dict(id="wikidata", name="Wikidata: paintings in collections worldwide", city="Worldwide", repo="wikidata.org",
         fetch=wikidata_fetch, parse=wikidata,
         images="Wikimedia Commons links; most are public domain. Museums already in art-index are skipped."),
    dict(id="mds", name="Museum Data Service (UK museums)", city="United Kingdom", repo="museumdata.uk",
         fetch=mds_fetch, parse=mds,
         images="Links from each museum's own records (only works with an online picture); licences vary by museum, mostly CC BY-NC."),
]
