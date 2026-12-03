<h1 align="center">art-index</h1>

<p align="center">
  <b>About two million artworks from 21 museums, in one file you can search on your own laptop.</b><br>
  The Met, MoMA, the National Gallery of Art, the Smithsonian, Cleveland, the Fitzwilliam, Tate and more,<br>
  merged from their open data and rebuilt every month.
</p>

<p align="center">
  <a href="https://github.com/arnavgo1998/art-index/actions/workflows/build.yml"><img alt="Monthly build" src="https://github.com/arnavgo1998/art-index/actions/workflows/build.yml/badge.svg"></a>
  <a href="https://github.com/arnavgo1998/art-index/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/arnavgo1998/art-index?label=latest%20index&color=e96a28"></a>
  <img alt="Python 3.8+, no dependencies" src="https://img.shields.io/badge/python-3.8%2B%20·%20no%20dependencies-3c4590">
  <img alt="Data: museums' open data, mostly CC0" src="https://img.shields.io/badge/data-mostly%20CC0-6b8f71">
</p>

---

## Why this exists

This is a personal project. I make two small magazines for my own reading, and I wanted their covers and pictures to come from real museum collections, not generated images: a Hogarth print for a story about debt, a ragamala painting for an issue on Indian music.

The museums had already done the generous part. Many publish their entire catalogue for free. But each one does it differently. The Met publishes one 341 MB spreadsheet, Minneapolis 200,000 little files, the Smithsonian a cloud bucket. So finding *the* right picture meant asking each museum separately, one question at a time.

art-index merges those catalogues into one drawer. You download it once, search everything at once, offline, in a fraction of a second, and then fetch only the picture you chose.

## Try it

```bash
git clone https://github.com/arnavgo1998/art-index && cd art-index
python3 art.py get --pictures        # about 190 MB: every work with a downloadable picture
python3 art.py search "card players" --images
```

```
met:435868   The Card Players                  Paul Cézanne                  1890–92    ★ PD
moma:79052   Card Player                       Pablo Picasso                 1913–14    ◉
tate:99450   Study for ‘The Card Players’      William Roberts               c.1937–8   ◉
moma:127184  Card Players                      Olympe Aguado de las Marismas c. 1860    ◉
```

<sub>★ museum highlight · ◉ picture available · PD public domain</sub>

Then look closer, and take the picture home:

```bash
python3 art.py show met:435868                 # title, artist, date, medium, curator text, credit, museum page
python3 art.py image met:435868 cezanne.jpg    # downloads the picture
```

## What you can ask it

EXAMPLES_TABLE

Searches match every word, handle word endings (*storms* finds *storm*), and rank museum highlights and works with pictures first. If nothing has every word, you get the closest matches.

<details>
<summary><b>All the options</b></summary>

| Option | What it does |
|---|---|
| `--images` | only works whose picture can be downloaded |
| `--pd` | only public-domain / open-access works |
| `--highlights` | only works the museum flags as highlights |
| `--from 1600 --to 1800` | made within these years (negative years are BCE) |
| `--museum met,nga,fsg` | only these museums (codes below) |
| `--kind print` | object type: painting, print, photograph, textile, … |
| `--limit 50` · `--json` | more results · machine-readable output |

Queries use [SQLite FTS5 syntax](https://www.sqlite.org/fts5.html#full_text_query_syntax): `"exact phrase"`, `OR`, `NOT`, `paint*`, and field filters `title:`, `artist:`, `culture:`, `kind:`, `medium:`, `tags:`, `description:`.

</details>

## What's inside

MUSEUM_TABLE

This month's exact numbers, and how many works have pictures, are in [`build-report.md`](build-report.md).

## How it works

```
 21 museums' open data          monthly GitHub Action              you
 (GitHub repos, a cloud    ──▶  build_index.py downloads it,  ──▶  art.py get
  bucket, spreadsheets,         sources.py reads each format,      art.py search
  200,000 little files)         SQLite + full-text index,          art.py image
                                published as a release
```

Two editions are published on the 2nd of every month:

- **`art-index-pictures.sqlite.gz`** (`art.py get --pictures`): only works with a downloadable picture. Best for finding images.
- **`art-index.sqlite.gz`** (`art.py get`): everything, including works with no picture online.

Pictures come from the museums themselves when you ask for them. Where a museum offers IIIF (the National Gallery, the Fitzwilliam), you can ask for any size. For the Met and Chicago, `art.py image` makes one call to the museum for that one work.

<details>
<summary><b>Using the file directly (SQL, Datasette, DuckDB)</b></summary>

It's a plain SQLite file. Each work has the same fields:

`uid` (e.g. `met:45434`) · `museum` · `object_id` · `title` · `artist` · `artist_bio` · `date` · `year_from` · `year_to` · `culture` · `kind` · `medium` · `department` · `tags` · `description` · `public_domain` · `highlight` · `image_url` · `iiif` · `image_w` · `image_h` · `page_url` · `credit`

```sql
SELECT a.uid, a.title, a.artist, a.date
FROM search JOIN artworks a ON a.rowid = search.rowid
WHERE search MATCH 'tags:ocean AND title:night' AND a.public_domain = 1
ORDER BY bm25(search) LIMIT 20;
```

Open it with Python, R, DuckDB, [Datasette](https://datasette.io) or DB Browser for SQLite.

</details>

<details>
<summary><b>Building it yourself, or adding a museum</b></summary>

`python3 build_index.py` downloads everything and builds both editions. It needs a few gigabytes of free disk; most of the time goes on downloading. If one museum's data fails, that museum is skipped and flagged in the build report, and the rest still builds.

Adding a museum takes one entry at the bottom of `sources.py`: where its files are, and a short function that reads them. Good next candidates publish their data outside GitHub: the Rijksmuseum, Harvard Art Museums, the V&A, Paris Musées, SMK, and the full Art Institute of Chicago dump. These two lists help in finding more: [museums on GitHub](https://github.com/Ambrosiani/museums-on-github) and [art-datasets](https://github.com/georgeblck/art-datasets).

</details>

## Rights and thanks

- **The data belongs to the museums.** Almost all publish their catalogue under [CC0](https://creativecommons.org/publicdomain/zero/1.0/), free for any use. The Art Institute of Chicago and the Walters set their terms in their own repositories. Please credit the museum when you use a record; `credit` and `page_url` are there for that.
- **Pictures have their own terms,** set by each museum. `public_domain` marks the ones released as open access. Most of MoMA's, Tate's, the Whitney's and the Fitzwilliam's pictures are in copyright or limited to non-commercial use.
- **The code** here is MIT-licensed.

art-index is a personal project. It is not made or endorsed by any of these museums, and it only exists because they chose to share. Thank you to every one of them.
