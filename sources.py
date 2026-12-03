"""The museums in art-index: where each one's data lives and how to read it.

Each source has an id, a fetch list (files to download into data/raw/) and a parser
that yields records in the common shape (see COLS in build_index.py). To add a museum,
add one entry to SOURCES at the bottom. A source that fails to download or parse is
skipped and reported; the rest of the index still builds.
"""
import csv
import glob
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
         files={"aic.jsonl": f"{GH}/art-institute-of-chicago/api-data/main/getting-started/allArtworks.jsonl"},
         parse=aic, images="Not in this file: title, artist and department only; images via AIC's IIIF API."),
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
]
