# Spotify Tracks as 5-star Linked Data

MEIC (FEUP), Seminars, Data Interoperability module.
Diogo Neves.

This project converts the [Spotify Tracks Dataset](https://doi.org/10.34740/KAGGLE/DSV/4372070)
(Pandya, 2022), a 3-star CSV on Kaggle, into 5-star Linked Open Data. The output is RDF that
uses the Music Ontology, Dublin Core and FOAF. It is validated against a SHACL application
profile and linked to Wikidata.

## Persistent identifiers

- `https://w3id.org/spotify-tracks/terms/` redirects to the minted vocabulary (OWL, Turtle).
- `https://w3id.org/spotify-tracks/shapes/` redirects to the SHACL shapes (Turtle).
- Anything else redirects to this repository's GitHub Pages site.

## Files

| File | What it is |
|---|---|
| `dataset.csv` | Source data, unchanged (Kaggle download) |
| `application-profile.md` | Linked Data Application Profile: data model, vocabulary alignment, constraints matrix |
| `spotify-tracks-terms.ttl` | Minted vocabulary |
| `spotify-tracks-shapes.ttl` | SHACL shapes (the constraints matrix as code) |
| `pipeline.py` | Conversion pipeline |
| `cache/` | Cached Wikidata answers, so a rerun gives the same links |

## Running

```sh
pip install -r requirements.txt
python pipeline.py                # full run
python pipeline.py --limit 2000   # quick test on 2000 tracks
python pipeline.py --offline      # use only cache/, no Wikidata queries
python pipeline.py --offline --doi 10.5281/zenodo.NNN --issued YYYY-MM-DD   # release build
```

`--doi` and `--issued` only change the dataset metadata (`dcterms:identifier`, `dcat:landingPage`,
`dcterms:issued`); with the same cache, two runs with the same arguments give the same triples.

Output in `output/`. These files are not committed; the dataset snapshot is archived on Zenodo.

- `spotify-tracks.ttl`: the 5-star dataset (about 2.1 million triples)
- `issues.csv`: every row or value the pipeline could not handle safely, and what it did
- `validation-report.txt`: pySHACL report (the run fails if the data does not conform)

## Pipeline stages

1. **Read** the CSV.
2. **Clean** the data. Exact duplicate rows are dropped. The single row with no artist is skipped, because a track needs at least one performer. When a track has conflicting values for one field, the first value is kept. `time_signature` values 0 and 1, which fall outside the documented 3..7 range, are kept as source codes. All of these cases are written to `issues.csv`. Each track id appears once in the output; its genres and popularity values are collected from all its rows.
3. **Reconcile** with Wikidata.
   - Tracks are matched exactly on Spotify track ID (P2207).
   - Artists are matched on their English label, but only against items that have a Spotify artist ID (P1902). A name that matches more than one item is not linked and is logged instead.
   - Every link is written as `owl:sameAs`.
4. **Map** to RDF following the constraints matrix. IRIs:
   - `https://w3id.org/spotify-tracks/track/{spotify track id}`
   - `https://w3id.org/spotify-tracks/artist/{hash of artist name}`
   - `https://w3id.org/spotify-tracks/release/{hash of album name + first artist}`
   - `https://w3id.org/spotify-tracks/dataset`: dataset metadata (DCAT, licence, source, profile)
5. **Validate** against `spotify-tracks-shapes.ttl` with pySHACL.
6. **Publish** `output/spotify-tracks.ttl`.

## Zenodo snapshots

- Project (this repository, release v1.0): [10.5281/zenodo.24842596](https://doi.org/10.5281/zenodo.24842596)
- 5-star dataset (`output/`): [10.5281/zenodo.24842023](https://doi.org/10.5281/zenodo.24842023)

## Licence

The code, vocabulary and shapes are under the MIT License (see `LICENSE`). The source data is
published under the Open Database License (ODbL 1.0), and the derived RDF data is released under
the same licence (share-alike). Please cite the original dataset:

> Pandya, M. (2022). Spotify Tracks Dataset [Data set]. Kaggle. <https://doi.org/10.34740/kaggle/dsv/4372070>

## Contacts

- DP Neves
  - GitHub: [@deenv](https://github.com/deenv)
