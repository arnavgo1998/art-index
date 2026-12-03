# art-index

**One searchable file of about two million artworks from 21 museums, rebuilt every month from their open data.**

Many great museums publish their whole collection catalogue for free: the Met, MoMA, the National Gallery of Art, the Smithsonian, Cleveland, the Fitzwilliam and more. But each one publishes it in a different place, format and shape. Some use a 341 MB spreadsheet, some 200,000 little files, some a cloud bucket. If you want to ask *"show me every public-domain storm scene painted before 1900"*, you'd have to go to each museum separately.

art-index gathers them into a single SQLite file you can download once and search instantly on your own machine. No API keys, no rate limits, nothing to install beyond Python.

Think of it as the museums' card catalogues, merged into one drawer you can carry around.

```
$ python3 art.py search "card players" --images
met:435868   The Card Players                         Paul Cézanne                 1890–92        ★PD
moma:79052   Card Player                              Pablo Picasso                1913–14        ◉
tate:99450   Study for ‘The Card Players’             Roberts, William             c.1937–8       ◉
moma:127184  Card Players                             Olympe Aguado de las Marismas c. 1860       ◉

★ museum highlight   ◉ picture link in the data   PD public domain / open access
```

## Quick start

You need Python 3.8 or newer. Nothing else.

```bash
git clone https://github.com/arnavgo1998/art-index && cd art-index
python3 art.py get              # downloads the latest index (about 310 MB; unpacks to about 1.3 GB)
python3 art.py get --pictures   # or the smaller edition: only works with a downloadable picture (about 190 MB)

python3 art.py search "storm bridge rain"
python3 art.py search "raga" --images --from 1550 --to 1850
python3 art.py search "money lender" --pd
python3 art.py search 'artist:hokusai wave' --highlights
python3 art.py show met:45434                  # everything known about one work
python3 art.py image met:45434 wave.jpg        # download its picture
python3 art.py museums                         # what's inside
```

Or skip the tool and download the file straight from the [latest release](https://github.com/arnavgo1998/art-index/releases/latest). Then open it with anything that reads SQLite: Python, R, DuckDB, [Datasette](https://datasette.io), DB Browser for SQLite.

## Searching

`art.py search` takes plain words and finds works that contain all of them, ranked by how well they match. Museum highlights and works with pictures rise to the top. If no work has every word, it shows the closest. Word endings are handled, so *storms* finds *storm*.

| Option | What it does |
|---|---|
| `--images` | only works whose picture can be downloaded |
| `--pd` | only public-domain / open-access works |
| `--highlights` | only works the museum flags as highlights |
| `--from 1600 --to 1800` | works made in this span (negative years are BCE) |
| `--museum met,nga,fsg` | only these museums (codes below) |
| `--kind print` | object type: painting, print, photograph, textile, … |
| `--limit 50`, `--json` | more results; machine-readable output |

The query uses [SQLite FTS5 syntax](https://www.sqlite.org/fts5.html#full_text_query_syntax), so you can also write `"exact phrase"`, `OR`, `NOT`, `paint*`, and limit a word to one field: `title:`, `artist:`, `culture:`, `kind:`, `medium:`, `tags:`, `description:`.

From SQL:

```sql
SELECT a.uid, a.title, a.artist, a.date
FROM search JOIN artworks a ON a.rowid = search.rowid
WHERE search MATCH 'tags:ocean AND title:night' AND a.public_domain = 1
ORDER BY bm25(search) LIMIT 20;
```

## What's inside

The numbers below are from the current build. Each month's exact counts are in [`build-report.md`](build-report.md).

| Code | Museum | Works | Pictures |
|---|---|---:|---|
| `met` | The Metropolitan Museum of Art, New York | 503,480 | one lookup per work through the Met's API; CC0 where public domain |
| `fitz` | The Fitzwilliam Museum, Cambridge | 267,125 | 94,568 IIIF links (non-commercial use) |
| `moma` | The Museum of Modern Art, New York | 161,039 | 96,016 links; most works in copyright |
| `nga` | National Gallery of Art, Washington | 146,260 | 120,017 IIIF links, any size; open access is CC0 |
| `aic` | Art Institute of Chicago | 139,752 | via AIC's IIIF API, one lookup per work |
| `mia` | Minneapolis Institute of Art | 101,537 | not in the data; see each work's page |
| `tate` | Tate, London (2014 snapshot) | 69,201 | 58,415 thumbnails (CC BY-NC-ND) |
| `cma` | The Cleveland Museum of Art | 68,820 | 41,869 links; CC0 works marked |
| `fng` | Finnish National Gallery, Helsinki | 40,089 | not in the data |
| `whitney` | Whitney Museum of American Art, New York | 27,064 | not in the data; mostly in copyright |
| `walters` | The Walters Art Museum, Baltimore | 22,193 | 20,940 links |
| `mplus` | M+, Hong Kong | 19,052 | not in the data, but picture descriptions are, and are searchable |
| `wcma` | Williams College Museum of Art | 17,092 | not in the data |
| `saam` `npg` `fsg` `hmsg` `nmafa` `chndm` `nmaahc` `nmai` | The Smithsonian's eight art museums: American Art, the Portrait Gallery, Asian Art (Freer and Sackler), the Hirshhorn, African Art, Cooper Hewitt (design), African American History and Culture, and the American Indian | counted in each monthly build | high-resolution links; CC0 where marked |

Every record has the same fields:

`uid` (e.g. `met:45434`), `museum`, `object_id`, `title`, `artist`, `artist_bio`, `date` (as the museum writes it), `year_from` and `year_to`, `culture`, `kind`, `medium`, `department`, `tags`, `description` (curator text, label copy or a picture description, where the museum gives one), `public_domain` (1, 0, or empty if unknown), `highlight`, `image_url`, `iiif`, `image_w`, `image_h`, `page_url` and `credit`.

`iiif` is an image address that can serve any size: add `/full/!2000,2000/0/default.jpg` for a picture up to 2,000 pixels on its longest side.

## How it's built

`build_index.py` downloads each museum's latest published data. `sources.py` holds one short reader per museum, which turns its format into the shared fields. Everything goes into SQLite with a full-text index. A GitHub Action does this on the 2nd of every month and publishes two files as a release:

- **`art-index.sqlite.gz`**: every work.
- **`art-index-pictures.sqlite.gz`**: only the works whose picture can be downloaded. This is the one to use for finding images.

If a museum's data fails to download or changes shape, that museum is skipped and flagged in the build report, and the rest still builds.

To build it yourself: `python3 build_index.py`. It needs a few gigabytes of free disk; most of the time goes on downloading.

**Adding a museum** takes one entry in `SOURCES` at the bottom of `sources.py`: where its files are, and a small function that reads them. Pull requests are welcome. Good candidates that publish their data elsewhere than GitHub include the Rijksmuseum, the full Art Institute of Chicago dump, Harvard Art Museums, the V&A, Paris Musées and SMK. Two lists help in finding more: [museums on GitHub](https://github.com/Ambrosiani/museums-on-github) and [art-datasets](https://github.com/georgeblck/art-datasets).

## Rights and credit

- **The data belongs to the museums.** Almost all of them publish their catalogue data under [CC0](https://creativecommons.org/publicdomain/zero/1.0/), free for any use. The Art Institute of Chicago and the Walters set their terms in their own repositories, linked from `sources.py`. Please credit the museum when you use a record; `page_url` and `credit` are there for that.
- **Pictures are a separate matter.** A picture's terms are set by its museum. `public_domain` marks the ones a museum has released as open access. MoMA's, Tate's, the Whitney's and the Fitzwilliam's pictures are mostly in copyright or limited to non-commercial use.
- **The code** in this repository is MIT-licensed.

art-index is an independent project, not made or endorsed by any of these museums. It exists because they chose to share. Thank you to every museum listed above for opening their collections.
