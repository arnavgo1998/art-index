<h1 align="center">art-index</h1>

<p align="center">
  <b>Nearly five million artworks from 29 museums and libraries, in one file you can search on your own laptop.</b><br>
  The Met, MoMA, the National Gallery of Art, the Smithsonian, Cleveland, the Fitzwilliam, Tate and more,<br>
  merged from their open data and refreshed every year.
</p>

<p align="center">
  <a href="https://github.com/arnavgo1998/art-index/actions/workflows/build.yml"><img alt="Yearly build" src="https://github.com/arnavgo1998/art-index/actions/workflows/build.yml/badge.svg"></a>
  <a href="https://github.com/arnavgo1998/art-index/releases/latest"><img alt="Latest index" src="https://img.shields.io/github/v/release/arnavgo1998/art-index?label=latest%20index&color=e96a28"></a>
  <img alt="Python 3.8+, no dependencies" src="https://img.shields.io/badge/python-3.8%2B%20·%20no%20dependencies-3c4590">
  <img alt="Data: the museums' open data, mostly CC0" src="https://img.shields.io/badge/data-mostly%20CC0-6b8f71">
</p>

<p align="center"><img src="docs/hero.jpg" alt="A mosaic of public-domain artworks found with art-index: Hokusai, Vermeer's Milkmaid, Rembrandt's Night Watch, Seurat, Hammershøi, Caillebotte, Monet, a ragamala painting, Whistler, Bruegel, Rembrandt, a Cooper Hewitt wallpaper design, Van Gogh and more" width="100%"></p>

---

## What it is

Many of the world's great museums give their entire catalogue away for free. **art-index collects 29 of those catalogues and merges them into a single search engine that runs on your own computer.**

You download one file (about 930 MB), and then you can ask it anything: *storm scenes painted before 1850*, *ragamala paintings with pictures*, *public-domain portraits of card players*. You get answers from every museum at once, in a fraction of a second, with no account, no API key and no waiting. When you find a work you love, one more command downloads its picture from the museum.

Think of it as every museum's card catalogue, merged into one drawer you can carry around.

| | |
|---|---|
| **4,776,750** artworks | **3,301,075** with a picture you can download |
| **27** museums and libraries in the US, UK, the Netherlands, Denmark, Finland and Hong Kong, plus paintings worldwide via Wikidata | refreshed automatically **every January**, and whenever a museum is added |
| **one** SQLite file | **zero** dependencies beyond Python |

## How I use it

This is a personal project. I make two small magazines for my own reading, delivered to my Kindle each week: **Margin**, on business and the world, and **Folio**, on culture and taste. I wanted every cover to be a real artwork chosen for its meaning, not a generated image. A debtors' prison for a story about debt. A card game for a standoff between lenders and borrowers. A sudden storm for the week a giant share sale met a falling market.

Finding *the* right picture used to mean asking each museum separately, one question at a time. Now the editor runs a search, reads a shortlist from every museum at once, and fetches the one picture it needs. Every cover below started as a search in art-index:

<p align="center"><img src="docs/how-i-use-it.jpg" alt="Six Margin covers and four Folio covers, each labelled with the art-index search that found its artwork: Hogarth, Cézanne, Sartain, Hammershøi, Hiroshige, Salomon de Caus, Caillebotte, Niwa Tokei, Walker Evans and a ragamala painting" width="100%"></p>

## Try it

```bash
git clone https://github.com/arnavgo1998/art-index && cd art-index
python3 art.py get --pictures                    # about 930 MB: every work with a downloadable picture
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
python3 art.py show met:435868                 # title, artist, date, medium, curator's text, credit, museum page
python3 art.py image met:435868 cezanne.jpg    # downloads the picture from the museum
```

## What you can ask it

<p align="center"><img src="docs/search-storm.jpg" alt="Results for the search 'storm': public-domain storm scenes with pictures" width="100%"></p>
<p align="center"><img src="docs/search-raga.jpg" alt="Results for the search 'raga': ragamala paintings from 1550 to 1850" width="100%"></p>
<p align="center"><img src="docs/search-night-ocean.jpg" alt="Results for the search 'night ocean': nocturnes and sea paintings" width="100%"></p>
<p align="center"><img src="docs/search-copenhagen.jpg" alt="Results for the search 'copenhagen': Danish Golden Age paintings from SMK and the Met" width="100%"></p>
<p align="center"><img src="docs/search-winter-skating.jpg" alt="Results for the search 'winter skating': skating scenes by Winslow Homer, Currier and Ives and others" width="100%"></p>
<p align="center"><img src="docs/search-moon.jpg" alt="Results for the search 'moon': Caspar David Friedrich, a Korean moon jar and more" width="100%"></p>
<p align="center"><img src="docs/search-tulip.jpg" alt="Results for the search 'tulip': tulip paintings, textiles and vases" width="100%"></p>

A few more, all real results from the current index:

| You search | You get |
|---|---|
| `"money lender" --pd` | Thomas Rowlandson's *Money Lenders* (1784), at the Met |
| `"stock certificate"` | Roger Brown's *One Share Art Stock* (1989) at the National Gallery, and a 1691 share certificate of the Royal African Company at the Smithsonian |
| `'artist:hokusai wave' --highlights` | *The Great Wave*, both of the Met's impressions |
| `"ocean night" --museum fsg` | Whistler's *Nocturne: Blue and Silver* in the Freer Gallery |
| `"wallpaper garden" --museum chndm` | an 1820s design, *Garden seen through an Alcove*, at Cooper Hewitt |

Searches match every word, understand word endings (*storms* finds *storm*), and put museum highlights and works with pictures first. If no work has every word, you get the closest matches.

<details>
<summary><b>All the search options</b></summary>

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

<p align="center"><img src="docs/whats-inside.png" alt="Bar chart of works per museum, showing how many have downloadable pictures" width="100%"></p>

<details>
<summary><b>Museum codes, for <code>--museum</code></b></summary>

| Code | Museum |
|---|---|
| `met` | The Metropolitan Museum of Art, New York |
| `rijks` | Rijksmuseum, Amsterdam (a 2020 snapshot; many titles in Dutch) |
| `loc` | Library of Congress, Prints and Photographs, Washington |
| `wikidata` | Paintings with pictures from collections worldwide, via Wikidata (museums already here are left out) |
| `smk` | SMK, National Gallery of Denmark, Copenhagen |
| `nypl` | The New York Public Library (its public-domain release) |
| `vam` | Victoria and Albert Museum, London (works with pictures, via the UK's Museum Data Service) |
| `uk-nmni` | National Museums Northern Ireland (via the Museum Data Service) |
| `uk-gac` | Government Art Collection, UK (via the Museum Data Service) |
| `fitz` | The Fitzwilliam Museum, Cambridge |
| `moma` | The Museum of Modern Art, New York |
| `nga` | National Gallery of Art, Washington |
| `aic` | Art Institute of Chicago |
| `mia` | Minneapolis Institute of Art |
| `tate` | Tate, London (a 2014 snapshot) |
| `cma` | The Cleveland Museum of Art |
| `fng` | Finnish National Gallery, Helsinki |
| `whitney` | Whitney Museum of American Art, New York |
| `walters` | The Walters Art Museum, Baltimore |
| `mplus` | M+, Hong Kong |
| `wcma` | Williams College Museum of Art |
| `nmai` | Smithsonian: National Museum of the American Indian |
| `chndm` | Smithsonian: Cooper Hewitt, Smithsonian Design Museum |
| `nmaahc` | Smithsonian: National Museum of African American History and Culture |
| `saam` | Smithsonian American Art Museum |
| `npg` | Smithsonian: National Portrait Gallery |
| `fsg` | Smithsonian: National Museum of Asian Art (Freer and Sackler) |
| `hmsg` | Smithsonian: Hirshhorn Museum and Sculpture Garden |
| `nmafa` | Smithsonian: National Museum of African Art |

Exact counts for the latest build are in [`build-report.md`](build-report.md).

</details>

## How it works

<p align="center"><img src="docs/how-it-works.png" alt="29 collections' open data, then a yearly build that reads each format into one SQLite file, then you search it with art.py" width="100%"></p>

Each museum publishes its data its own way: one big spreadsheet, a cloud bucket, a folder of 200,000 small files. `sources.py` holds a short reader for each, which turns every record into the same 23 fields. `build_index.py` puts them all into SQLite with a full-text search index. A GitHub Action runs it every January (and by hand whenever a museum is added) and publishes two files as a [release](https://github.com/arnavgo1998/art-index/releases/latest):

- **`art-index-pictures.sqlite.gz`** (about 930 MB, `art.py get --pictures`): works with a downloadable picture. Best for finding images.
- **`art-index.sqlite.gz`** (about 1.2 GB, `art.py get`): everything, including works with no picture online.

Pictures are never copied into the index. They come straight from each museum when you ask for one. Where a museum offers IIIF (the National Gallery, the Fitzwilliam), you can request any size. For the Met and Chicago, `art.py image` makes one call to the museum for that one work.

<details>
<summary><b>Using the file directly (SQL, Datasette, DuckDB)</b></summary>

It's a plain SQLite file. Every work has the same fields:

`uid` (e.g. `met:45434`) · `museum` · `object_id` · `title` · `artist` · `artist_bio` · `date` · `year_from` · `year_to` · `culture` · `kind` · `medium` · `department` · `tags` · `description` · `public_domain` · `highlight` · `image_url` · `iiif` · `image_w` · `image_h` · `page_url` · `credit`

```sql
SELECT a.uid, a.title, a.artist, a.date
FROM search JOIN artworks a ON a.rowid = search.rowid
WHERE search MATCH 'tags:ocean AND title:night' AND a.public_domain = 1
ORDER BY bm25(search) LIMIT 20;
```

Open it with Python, R, DuckDB, [Datasette](https://datasette.io) or DB Browser for SQLite.

</details>

## Add your museum

**art-index grows one collection at a time, and anyone can add one.**

- **Museums, libraries and archives:** if you publish your collection data openly, [open an "Add a museum" request](https://github.com/arnavgo1998/art-index/issues/new?template=add-a-museum.yml). Tell us where the data lives and its licence; no code needed. We'll write the reader, credit you, and your collection joins the index as soon as its reader is in.
- **Developers:** each museum is one short reader in `sources.py`. [CONTRIBUTING.md](CONTRIBUTING.md) shows how to write one, test it and send a pull request.
- **Everyone else:** know a collection that should be here? Suggest it with the same form.

<details>
<summary><b>Building it yourself, or adding a museum</b></summary>

`python3 build_index.py` downloads everything and builds both editions. It needs a few gigabytes of free disk; most of the time goes on downloading. If one museum's data fails, that museum is skipped and flagged in the build report, and the rest still builds.

Adding a museum takes one entry at the bottom of `sources.py`: where its files are, and a short function that reads them. Good next candidates: Harvard Art Museums and the Cooper Hewitt's own API (both need a free key), Paris Musées, Europeana's aggregated collections, and the National Gallery of Victoria. These lists help in finding more: [museums on GitHub](https://github.com/Ambrosiani/museums-on-github) and [art-datasets](https://github.com/georgeblck/art-datasets).

`docs/make_showcase.py` (run by the "Make the README pictures" action) makes the artwork pictures on this page from the live index.

</details>

## Rights and thanks

- **The data belongs to the museums.** Almost all of them publish their catalogue under [CC0](https://creativecommons.org/publicdomain/zero/1.0/), free for any use. The Art Institute of Chicago and the Walters set their terms in their own repositories; Chicago's descriptions are CC BY. The V&A's records come through the UK's [Museum Data Service](https://museumdata.uk), each under its museum's licence (the V&A's are CC BY-NC), the Library of Congress marks rights item by item, and Wikidata is CC0 (its pictures sit on Wikimedia Commons, each with its own licence). Please credit the museum when you use a record; `credit` and `page_url` are there for that.
- **Pictures have their own terms,** set by each museum. `public_domain` marks the ones released as open access. Most of MoMA's, Tate's, the Whitney's and the Fitzwilliam's pictures, and the V&A's, are in copyright or limited to non-commercial use. Every artwork shown on this page is in the public domain.
- **The code** here is MIT-licensed.

art-index is a personal project, not made or endorsed by any of these museums. It only exists because they chose to share. Thank you to every one of them, and to the Wikidata volunteers who catalogued the world's paintings.
