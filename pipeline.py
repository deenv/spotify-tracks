"""
Spotify Tracks -> 5-star Linked Data pipeline.

stages:
  1. read       read the source CSV
  2. clean      deterministic fixes; anything doubtful goes to output/issues.csv
  3. reconcile  link tracks and artists to Wikidata (cached in cache/)
  4. map        build the RDF graph following the LDAP (application-profile.md)
  5. validate   check the graph against spotify-tracks-shapes.ttl (pySHACL)
  6. publish    write output/spotify-tracks.ttl

Usage:
  python pipeline.py                 full run
  python pipeline.py --limit 2000    only the first 2000 tracks (quick test)
  python pipeline.py --offline       do not query Wikidata, use the cache only
  python pipeline.py --doi 10.5281/zenodo.NNN --issued 2026-12-10
                                     record the Zenodo DOI and release date in the dataset metadata
"""

import argparse
import csv
import hashlib
import json
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import requests
from pyshacl import validate
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF, OWL, RDF, XSD

HERE = Path(__file__).parent
SOURCE_CSV = HERE / "dataset.csv"
SHAPES = HERE / "spotify-tracks-shapes.ttl"
OUT = HERE / "output"
CACHE = HERE / "cache"

BASE = "https://w3id.org/spotify-tracks/"
MO = Namespace("http://purl.org/ontology/mo/")
EX = Namespace(BASE + "terms/")
TRACK = Namespace(BASE + "track/")
ARTIST = Namespace(BASE + "artist/")
RELEASE = Namespace(BASE + "release/")
WD = Namespace("http://www.wikidata.org/entity/")

DATASET_IRI = URIRef(BASE + "dataset")
CREATOR = URIRef("https://github.com/deenv")
SOURCE_DOI = URIRef("https://doi.org/10.34740/KAGGLE/DSV/4372070")
# Licence of the source as declared on Kaggle. The derived data keeps it (share-alike).
LICENSE = URIRef("https://opendatacommons.org/licenses/odbl/1-0/")

WDQS = "https://query.wikidata.org/sparql"
USER_AGENT = "spotify-tracks-ld-pipeline/1.0 (student project; python-requests)"

# Same column -> property mapping as the constraints matrix (application-profile.md, section 3).
SCORES = {
    "danceability": EX.spotifyDanceability,
    "energy": EX.spotifyEnergy,
    "acousticness": EX.spotifyAcousticness,
    "instrumentalness": EX.spotifyInstrumentalness,
    "liveness": EX.spotifyLiveness,
    "speechiness": EX.spotifySpeechiness,
    "valence": EX.spotifyValence,
    "tempo": EX.tempoBpm,
    "loudness": EX.spotifyLoudnessDb,
}
CODES = {"key": EX.keyCode, "mode": EX.modeCode, "time_signature": EX.timeSignatureCode}


# issues log

ISSUES = []


def issue(row, track_id, field, value, problem, action):
    ISSUES.append({"row": row, "track_id": track_id, "field": field,
                   "value": value, "issue": problem, "action": action})


# 1. read

def read():
    df = pd.read_csv(SOURCE_CSV, index_col=0)
    df.index.name = "row"
    print(f"[read] {len(df)} rows, {df.track_id.nunique()} distinct track ids")
    return df


# 2. clean

def split_artists(value):
    return [a.strip() for a in str(value).split(";") if a.strip()]

def clean(df):
    # exact duplicate rows carry no information
    dups = df[df.duplicated()]
    for row, r in dups.iterrows():
        issue(row, r.track_id, "*", "", "exact duplicate row", "dropped")
    df = df.drop_duplicates()

    # rows without artists: a track needs at least one performer (LDAP card. 1..*)
    no_artist = df[df.artists.isna()]
    for row, r in no_artist.iterrows():
        issue(row, r.track_id, "artists", "", "missing artist (also missing title/album)",
              "track skipped")
    df = df[df.artists.notna()]

    # time_signature 0 and 1 are outside the documented 3..7 range; kept as source code
    bad_ts = df[~df.time_signature.between(3, 7)]
    for row, r in bad_ts.iterrows():
        issue(row, r.track_id, "time_signature", r.time_signature,
              "outside documented range 3..7", "kept as source code")

    # one value per track is expected for everything except genre and popularity
    single = ["artists", "album_name", "track_name", "duration_ms", "explicit",
              *SCORES, *CODES]
    grouped = df.reset_index().groupby("track_id", sort=False)
    counts = grouped[single].nunique()
    for track_id, row in counts[(counts > 1).any(axis=1)].iterrows():
        g = df[df.track_id == track_id]
        for col in single:
            if row[col] > 1:
                issue(int(g.index[0]), track_id, col, " | ".join(map(str, g[col].unique())),
                      "conflicting values for the same track", "first value kept")

    firsts = grouped.first()
    genres = grouped.track_genre.agg(lambda s: sorted(s.unique()))
    popularity = grouped.popularity.agg(lambda s: sorted(int(p) for p in s.unique()))
    tracks = []
    for track_id, first in firsts.iterrows():
        tracks.append({
            "row": int(first.row),
            "track_id": track_id,
            "title": None if pd.isna(first.track_name) else str(first.track_name).strip(),
            "album": None if pd.isna(first.album_name) else str(first.album_name).strip(),
            "artists": split_artists(first.artists),
            "genres": genres[track_id],
            "popularity": popularity[track_id],
            "duration_ms": float(first.duration_ms),
            "explicit": bool(first.explicit),
            **{col: first[col] for col in SCORES},
            **{col: int(first[col]) for col in CODES},
        })
    print(f"[clean] {len(tracks)} tracks, {len(ISSUES)} issues logged")
    return tracks


# 3. reconcile

def sparql(query):
    for attempt in range(5):
        try:
            r = requests.post(WDQS, data={"query": query}, timeout=120,
                              headers={"Accept": "application/sparql-results+json",
                                       "User-Agent": USER_AGENT})
            if r.status_code == 200:
                return r.json()["results"]["bindings"]
            print(f"  WDQS answered {r.status_code}, retrying")
        except requests.RequestException as e:
            print(f"  WDQS error {e}, retrying")
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("Wikidata query service keeps failing; rerun later or use --offline")


def sparql_string(s, lang=None):
    s = s.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"' + (f"@{lang}" if lang else "")


def lookup(cache_file, keys, make_query, key_var, offline, batch=200):
    """Look up keys in Wikidata in batches. Returns {key: [qid, ...]}; misses are cached as []."""
    path = CACHE / cache_file
    cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = [k for k in dict.fromkeys(keys) if k not in cache]
    if offline:
        todo = []
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        found = {k: set() for k in chunk}
        for b in sparql(make_query(chunk)):
            found[b[key_var]["value"]].add(b["item"]["value"].rsplit("/", 1)[-1])
        cache.update({k: sorted(v) for k, v in found.items()})
        print(f"  {cache_file}: {min(i + batch, len(todo))}/{len(todo)}")
        if (i // batch) % 10 == 0:  # save now and then so an interrupted run is not lost
            CACHE.mkdir(exist_ok=True)
            path.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
        time.sleep(0.5)
    CACHE.mkdir(exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    return cache


def reconcile(tracks, offline):
    # Tracks: exact match on the Spotify track ID property (P2207).
    track_ids = [t["track_id"] for t in tracks]
    track_hits = lookup(
        "wikidata-tracks.json", track_ids,
        lambda ks: "SELECT ?key ?item WHERE { VALUES ?key { %s } ?item wdt:P2207 ?key . }"
                   % " ".join(sparql_string(k) for k in ks),
        "key", offline, batch=400)

    # Artists: English label match, restricted to items that have a Spotify artist ID (P1902),
    # i.e. that are known to be artists on Spotify. Ambiguous names are not linked.
    names = [a for t in tracks for a in t["artists"]]
    artist_hits = lookup(
        "wikidata-artists.json", names,
        lambda ks: "SELECT ?key ?item WHERE { VALUES ?label { %s } "
                   "?item rdfs:label ?label ; wdt:P1902 [] . BIND(STR(?label) AS ?key) }"
                   % " ".join(sparql_string(k, "en") for k in ks),
        "key", offline)

    track_links, artist_links = {}, {}
    for t in tracks:
        qids = track_hits.get(t["track_id"], [])
        if len(qids) == 1:
            track_links[t["track_id"]] = qids[0]
        elif len(qids) > 1:
            issue(t["row"], t["track_id"], "track_id", " ".join(qids),
                  "several Wikidata items share this Spotify ID", "not linked")
    for name in dict.fromkeys(names):
        qids = artist_hits.get(name, [])
        if len(qids) == 1:
            artist_links[name] = qids[0]
        elif len(qids) > 1:
            issue("", "", "artists", f"{name} -> {' '.join(qids)}",
                  "artist name matches several Wikidata items", "not linked")
    print(f"[reconcile] {len(track_links)} tracks and {len(artist_links)} artists linked to Wikidata")
    return track_links, artist_links


# 4. map

def key_hash(*parts):
    """Stable, source-traceable local id: hash of the source values that identify the entity."""
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def artist_iri(name):
    return ARTIST[key_hash(name)]


def release_iri(album, first_artist):
    # album_name alone is not unique ("Greatest Hits"), so the first credited artist is added
    return RELEASE[key_hash(album, first_artist)]


def decimal(v):
    return Literal(format(Decimal(str(v)), "f"), datatype=XSD.decimal)


def string(v):
    return Literal(v, datatype=XSD.string)


def build_graph(tracks, track_links, artist_links, issued, doi=None):
    g = Graph()
    for prefix, ns in [("mo", MO), ("ex", EX), ("dcterms", DCTERMS), ("foaf", FOAF),
                       ("owl", OWL), ("dcat", DCAT), ("wd", WD), ("track", TRACK),
                       ("artist", ARTIST), ("release", RELEASE)]:
        g.bind(prefix, ns)

    # dataset-level metadata (licence, provenance, profile it conforms to)
    g.add((DATASET_IRI, RDF.type, DCAT.Dataset))
    g.add((DATASET_IRI, DCTERMS.title, Literal("Spotify Tracks as Linked Data", lang="en")))
    g.add((DATASET_IRI, DCTERMS.description, Literal(
        "RDF version of the Spotify Tracks Dataset (Pandya, 2022), modelled with the Spotify "
        "Tracks Linked Data Application Profile and linked to Wikidata.", lang="en")))
    g.add((DATASET_IRI, DCTERMS.license, LICENSE))
    g.add((DATASET_IRI, DCTERMS.source, SOURCE_DOI))
    g.add((DATASET_IRI, DCTERMS.conformsTo, URIRef(BASE + "shapes")))
    g.add((DATASET_IRI, DCTERMS.issued, Literal(issued, datatype=XSD.date)))
    g.add((DATASET_IRI, DCTERMS.creator, CREATOR))
    g.add((CREATOR, RDF.type, FOAF.Person))
    g.add((CREATOR, FOAF.name, Literal("Diogo Neves")))
    if doi:  # the Zenodo record that archives this dataset
        doi_iri = URIRef("https://doi.org/" + doi)
        g.add((DATASET_IRI, DCTERMS.identifier, Literal(doi_iri)))
        g.add((DATASET_IRI, DCAT.landingPage, doi_iri))

    artists, releases = {}, {}
    for t in tracks:
        s = TRACK[t["track_id"]]
        g.add((s, RDF.type, MO.Track))
        g.add((s, DCTERMS.identifier, string(t["track_id"])))
        if t["title"]:
            g.add((s, DCTERMS.title, string(t["title"])))
        for name in t["artists"]:
            a = artist_iri(name)
            g.add((s, MO.performer, a))
            artists[a] = name
        if t["album"]:
            r = release_iri(t["album"], t["artists"][0])
            g.add((s, DCTERMS.isPartOf, r))
            releases[r] = t["album"]
        for genre in t["genres"]:
            g.add((s, EX.spotifyGenre, string(genre)))
        for p in t["popularity"]:
            g.add((s, EX.spotifyPopularity, Literal(p, datatype=XSD.integer)))
        g.add((s, MO.duration, Literal(t["duration_ms"], datatype=XSD.float)))
        g.add((s, EX.spotifyExplicit, Literal(t["explicit"], datatype=XSD.boolean)))
        for col, prop in SCORES.items():
            g.add((s, prop, decimal(t[col])))
        for col, prop in CODES.items():
            g.add((s, prop, Literal(t[col], datatype=XSD.integer)))
        if t["track_id"] in track_links:
            g.add((s, OWL.sameAs, WD[track_links[t["track_id"]]]))

    for a, name in artists.items():
        g.add((a, RDF.type, MO.MusicArtist))
        g.add((a, FOAF.name, string(name)))
        if name in artist_links:
            g.add((a, OWL.sameAs, WD[artist_links[name]]))
    for r, title in releases.items():
        g.add((r, RDF.type, MO.Release))
        g.add((r, DCTERMS.title, string(title)))

    print(f"[map] {len(g)} triples: {len(tracks)} tracks, {len(artists)} artists, "
          f"{len(releases)} releases")
    return g


# --------------------------------------------------------------------------- 5. validate

def check(g):
    shapes = Graph().parse(SHAPES, format="turtle")
    t0 = time.time()
    conforms, report_graph, report_text = validate(g, shacl_graph=shapes, inference="none")
    OUT.mkdir(exist_ok=True)
    (OUT / "validation-report.txt").write_text(report_text, encoding="utf-8")
    print(f"[validate] conforms={conforms} ({time.time() - t0:.0f}s), "
          f"report in output/validation-report.txt")
    return conforms


# --------------------------------------------------------------------------- 6. publish

def publish(g):
    OUT.mkdir(exist_ok=True)
    g.serialize(OUT / "spotify-tracks.ttl", format="turtle", encoding="utf-8")
    with open(OUT / "issues.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["row", "track_id", "field", "value", "issue", "action"])
        w.writeheader()
        w.writerows(ISSUES)
    print(f"[publish] output/spotify-tracks.ttl, output/issues.csv ({len(ISSUES)} issues)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="only convert the first N tracks")
    ap.add_argument("--offline", action="store_true", help="do not query Wikidata, use cache only")
    ap.add_argument("--doi", help="Zenodo DOI of the dataset snapshot, e.g. 10.5281/zenodo.123456")
    ap.add_argument("--issued", default=date.today().isoformat(),
                    help="release date written as dcterms:issued (YYYY-MM-DD, default today)")
    args = ap.parse_args()

    tracks = clean(read())
    if args.limit:
        tracks = tracks[:args.limit]
    track_links, artist_links = reconcile(tracks, args.offline)
    g = build_graph(tracks, track_links, artist_links, args.issued, args.doi)
    conforms = check(g)
    publish(g)
    if not conforms:
        sys.exit("SHACL validation failed: see output/validation-report.txt")


if __name__ == "__main__":
    main()
