# Adding a museum to art-index

art-index grows one collection at a time. Every museum, library or archive that publishes its collection data openly can be part of it, and there are two ways in.

## 1. Tell us about it (no code)

Open an issue with the **[Add a museum or collection](https://github.com/arnavgo1998/art-index/issues/new?template=add-a-museum.yml)** form. Say where the data lives, its licence, and whether it links to pictures. If you work at the institution, say so: we'll credit you, and it helps to know whom to ask about the data.

What works best, in order:

1. **A bulk download**: a CSV, JSON or XML file, or a GitHub repository, refreshed now and then (art-index refreshes everything once a year). The Met, MoMA and the National Gallery of Art all do this.
2. **A data dump** of an API (one big archive), like the Art Institute of Chicago's.
3. **An open API** that can page through everything without a key, like SMK's or the V&A's.

Ideal extras: a [CC0](https://creativecommons.org/publicdomain/zero/1.0/) licence for the data, a direct or [IIIF](https://iiif.io) link to each picture, a public-domain flag, and a link to each work's page.

## 2. Write the reader yourself (a pull request)

Each source is one entry in `SOURCES` at the bottom of [`sources.py`](sources.py), plus a short function that reads its files:

```python
def mymuseum():
    for r in rows("mymuseum.csv"):                      # files land in data/raw/
        yield rec(uid=f"mymuseum:{r['id']}", museum="mymuseum", object_id=r["id"],
                  title=clean(r["title"]), artist=clean(r["artist"]), date=clean(r["date"]),
                  kind=clean(r["type"]), medium=clean(r["medium"]),
                  public_domain=1 if r["open_access"] == "yes" else 0,
                  image_url=r["image"] or None, page_url=r["url"])

SOURCES += [dict(id="mymuseum", name="My Museum", city="Somewhere", repo="mymuseum/open-data",
                 files={"mymuseum.csv": "https://…/collection.csv"}, parse=mymuseum,
                 images="Direct links in the data; CC0.")]
```

`rec()` fills in anything you leave out, and works out `year_from` and `year_to` from the written date if you don't give them. The 23 fields are listed in the README.

To test it:

```bash
python3 build_index.py --only mymuseum      # builds just your source
python3 tools/check_source.py               # counts, samples, and whether picture links load
```

Or run the **Test sources** action on your fork. Open the pull request when it builds. Once it's merged, the maintainer runs the build and your collection is in the next release.

## Ground rules

- **Only openly published data.** No scraping websites that haven't offered their data, and no sign-up keys in the code. Keyed APIs can be added once the maintainer has a key, kept as a repository secret.
- **Pictures stay with their owners.** art-index stores links, never image files.
- **Credit every source.** Name and link the institution in `sources.py` and the README table.
