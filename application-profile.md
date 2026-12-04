# Linked Data Application Profile: Spotify Tracks

MEIC (FEUP) - Seminars - Workshop A (Data Interoperability)
Diogo Neves
Spotify Tracks Dataset

## 1. Data-driven model

| Entity | Selected class | Candidate classes | Reason |
|---|---|---|---|
| Track | `mo:Track` | `dbo:Song`, `dbo:MusicalWork` | Represents a track rather than an abstract musical work. |
| Artist | `mo:MusicArtist` | `foaf:Agent`, `dbo:MusicalArtist` | Specific to musical artists, including people and groups. |
| Release | `mo:Release` | `dbo:Album`, `mo:Record` | The `album_name` field may describe an album, single or EP; we should not assume every value is an album. |
| Dataset | `dcat:Dataset` | `void:Dataset`, `schema:Dataset` | One node describing the published data as a whole (licence, source, profile); DCAT is the W3C recommendation for data catalogues. |

Main relationships:
Track -> Artist (`mo:performer`)
Track -> Release (`dcterms:isPartOf`)
Track, Artist -> Wikidata item (`owl:sameAs`), when a reliable match exists.

## 2. Vocabulary alignment

We compare terms using semantic fit (correct meaning), stability/adoption (established vocabulary), and parsimony (avoid unnecessary vocabularies or extra entities). The selected terms below are drawn mainly from the Music Ontology, Dublin Core and FOAF.

### 2.1 Existing properties selected

| Data / relationship | Candidates considered | Selected term | Reason for selection |
|---|---|---|---|
| Track ID | `dcterms:identifier` | `dcterms:identifier` | Stores the source identifier separately from the RDF IRI. |
| Track / Release title | `dcterms:title`, `rdfs:label` | `dcterms:title` | Expresses a title, not just a general label. |
| Artist name | `foaf:name`, `rdfs:label` | `foaf:name` | Established property for an agent's name. |
| Duration (`duration_ms`) | `mo:duration`, `dcterms:extent`, `dbo:runtime` | `mo:duration` | Music-specific; the inspected ontology describes milliseconds with `xsd:float`. |
| Track → Artist | `dcterms:contributor`, `dcterms:creator`, `foaf:maker`, `mo:performer`, `dbo:artist` | `mo:performer` | Music Ontology property linking to the performing artist, keeping the artist relationship within the music vocabulary. |
| Track → Release | `dcterms:isPartOf`, `mo:track`, `dbo:album` | `dcterms:isPartOf` | General membership; `mo:track` points in the opposite direction, and `dbo:album` assumes an album. |
| Track / Artist → Wikidata | `owl:sameAs`, `skos:exactMatch`, `skos:closeMatch`, `rdfs:seeAlso` | `owl:sameAs` | States that both IRIs denote the same real-world entity, which is what the matches assert (same Spotify ID, or same name among Spotify artists), so Wikidata's statements apply to our resources; `skos` mapping properties are meant for concepts in vocabularies, and `rdfs:seeAlso` only points to more information. Only unambiguous matches are linked, to limit wrong identity claims. |
| Dataset metadata | `dcterms:title`, `dcterms:description`, `dcterms:license`, `dcterms:source`, `dcterms:creator`, `dcterms:issued`, `dcterms:identifier`, `dcterms:conformsTo`, `dcat:landingPage`; candidates `schema:license`, `prov:wasDerivedFrom` | Dublin Core terms + `dcat:landingPage` | The properties DCAT itself recommends for a `dcat:Dataset`; `dcterms:conformsTo` points to the SHACL shapes of this profile and `dcterms:source` to the original Kaggle DOI. |

### 2.2 Candidates for source-specific measurements

| CSV field(s) | Existing candidates examined | Proposed term(s) | Why not reuse the candidate directly? |
|---|---|---|---|
| track_genre | `mo:genre`, `dbo:genre` | `ex:spotifyGenre` | Both are object properties whose values must be genre resources (`mo:Genre`, `dbo:MusicGenre`); the source supplies a plain genre label. |
| popularity | Media Resources `ma:hasRating` / `ma:ratingValue` | `ex:spotifyPopularity` | Media ratings use a separate rating structure; this is a source-specific 0–100 score. |
| explicit | `dcterms:audience` | `ex:spotifyExplicit` | Intended audience is not the same as the source's explicit-content flag. |
| danceability | Audio Features `af:feature` | `ex:spotifyDanceability` | No checked direct property expresses this whole-track score. |
| energy, valence | `af:emotional_intensity` | `ex:spotifyEnergy`, `ex:spotifyValence` | Perceived energy, positive mood and emotional intensity are different concepts. |
| acousticness, instrumentalness, liveness | `af:confidence` | `ex:spotifyAcousticness`, `ex:spotifyInstrumentalness`, `ex:spotifyLiveness` | Generic confidence does not say which characteristic is estimated. |
| speechiness | `af:SpeechSegment`, `af:feature` | `ex:spotifySpeechiness` | A speech segment is not a whole-track numeric score. |
| tempo | `mo:bpm`, `mo:tempo`, `af:tempo` | `ex:tempoBpm` | `mo:bpm` applies to other musical entities; our model stores BPM directly on Track. |
| loudness | `af:Loudness`, `af:feature` | `ex:spotifyLoudnessDb` | These describe an analysis structure, not a direct Track property in dB. |
| key | `mo:key`, `af:key`, Music Projection `mp:Key` | `ex:keyCode` | Existing terms model a musical key or segment, not the source's integer code. |
| mode | `af:Major` / `af:Minor`, `mp:hasModeType` | `ex:modeCode` | Existing terms do not directly represent the source's 0/1 code. |
| time_signature | `af:TimeSignature`, `af:feature` | `ex:timeSignatureCode` | We preserve the original integer without inventing a full meter. |

## 3. Constraints matrix

| Label / description | RDF term | Domain | Range / encoding | Card. |
|---|---|---|---|---|
| Spotify track identifier | `dcterms:identifier` | Track | `xsd:string`; 22 alphanumeric characters | 1 |
| Track title | `dcterms:title` | Track | `xsd:string` | 0..1 |
| Credited artists | `mo:performer` | Track | Artist IRI (`mo:MusicArtist`) | 1..* |
| Associated release | `dcterms:isPartOf` | Track | Release IRI (`mo:Release`) | 0..1 |
| Assigned genres | `ex:spotifyGenre` | Track | `xsd:string`; source genre label | 1..* |
| Duration | `mo:duration` | Track | `xsd:float`; milliseconds ≥ 0 | 1 |
| Seven audio-feature scores | `ex:spotifyDanceability`, `ex:spotifyEnergy`, `ex:spotifyAcousticness`, `ex:spotifyInstrumentalness`, `ex:spotifyLiveness`, `ex:spotifySpeechiness`, `ex:spotifyValence` | Track | `xsd:decimal`; each in [0,1] | 1 each |
| Popularity score | `ex:spotifyPopularity` | Track | `xsd:integer`; 0–100 | 1..* |
| Explicit-content flag | `ex:spotifyExplicit` | Track | `xsd:boolean`; false may also mean unknown | 1 |
| Tempo | `ex:tempoBpm` | Track | `xsd:decimal`; BPM ≥ 0 | 1 |
| Loudness | `ex:spotifyLoudnessDb` | Track | `xsd:decimal`; dB, may be positive | 1 |
| Key code | `ex:keyCode` | Track | `xsd:integer`; −1..11 (−1 = undetected) | 1 |
| Mode code | `ex:modeCode` | Track | `xsd:integer`; {0,1} | 1 |
| Time-signature code | `ex:timeSignatureCode` | Track | `xsd:integer`; 0..7 (documented range is 3..7; source values 0 and 1 are kept and logged as issues) | 1 |
| Wikidata link | `owl:sameAs` | Track | Wikidata item IRI; only on an exact match of the Spotify track ID (P2207) | 0..1 |
| Artist name | `foaf:name` | Artist | `xsd:string`; non-empty | 1 |
| Wikidata link | `owl:sameAs` | Artist | Wikidata item IRI; only on an unambiguous English-label match among items with a Spotify artist ID (P1902) | 0..1 |
| Release title | `dcterms:title` | Release | `xsd:string`; non-empty | 1 |
| Dataset title | `dcterms:title` | Dataset | language-tagged string | 1 |
| Dataset description | `dcterms:description` | Dataset | language-tagged string | 1 |
| Dataset licence | `dcterms:license` | Dataset | IRI (ODbL 1.0) | 1 |
| Original source | `dcterms:source` | Dataset | IRI (DOI of the Kaggle dataset) | 1 |
| Application profile | `dcterms:conformsTo` | Dataset | IRI (`https://w3id.org/spotify-tracks/shapes`) | 1 |
| Creator | `dcterms:creator` | Dataset | IRI | 1..* |
| Release date | `dcterms:issued` | Dataset | `xsd:date` | 1 |
| Archive DOI | `dcterms:identifier`, `dcat:landingPage` | Dataset | DOI as string / IRI (Zenodo record) | 0..1 |

## 4. Terms to mint

The 15 local datatype properties below have domain `mo:Track`.

| Local property | Short definition | Datatype / value convention |
|---|---|---|
| `spotifyGenre` | Reported genre label | String; a track may have several |
| `spotifyPopularity` | Reported platform popularity score | Integer, 0–100 |
| `spotifyExplicit` | Reported explicit-content flag | Boolean; false may also mean unknown |
| `spotifyDanceability` | Estimated suitability for dancing | Decimal, [0,1] |
| `spotifyEnergy` | Estimated perceived intensity/activity | Decimal, [0,1] |
| `spotifyAcousticness` | Estimated acoustic character | Decimal, [0,1] |
| `spotifyInstrumentalness` | Estimated absence of vocals | Decimal, [0,1] |
| `spotifyLiveness` | Estimated live-audience presence | Decimal, [0,1] |
| `spotifySpeechiness` | Estimated spoken-word presence | Decimal, [0,1] |
| `spotifyValence` | Estimated musical positivity | Decimal, [0,1] |
| `tempoBpm` | Estimated tempo in beats per minute | Decimal, BPM |
| `spotifyLoudnessDb` | Reported overall loudness | Decimal, dB |
| `keyCode` | Source pitch-class code | Integer, −1..11; −1 means undetected |
| `modeCode` | Source major/minor code | Integer; 0 = minor, 1 = major |
| `timeSignatureCode` | Original time-signature integer | Integer, 0..7 (documented 3..7) |
