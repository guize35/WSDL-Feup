# Debtor–Asset Knowledge Graph (WSdL)

This repository builds a Debtor–Asset knowledge graph from raw Excel files, anonymizes sensitive data, enriches it with external sources (Wikidata and GeoNames), derives risk-related metrics, and exports RDF/Turtle you can explore in a simple GUI.

The typical pipeline is:

- Clean raw spreadsheets → data/cleaned/ALL_CLEANED.xlsx
- Anonymize sensitive fields → data/ANONYMIZED.xlsx + private mapping
- Enrich vehicles and locations → data/ENRICHED.xlsx
- Post-process and compute risk metrics → data/ENRICHED_FINAL.xlsx
- Convert to RDF → ontology/dakg.ttl
- Run reasoning + query in GUI → ontology/reasoned.ttl

## Project Layout

- `clean.py`: Cleans input Excel files under `data/`, derives helper columns (`MultiPerson`, `has_co_titular`, `num_guarantors`), filters poor vehicle entries, deduplicates, and writes per-file cleaned outputs plus `data/cleaned/ALL_CLEANED.xlsx`.
- `anonimize.py`: Deterministic, reversible pseudonymization of sensitive columns using a secret salt from `.env`. Writes `data/ANONYMIZED.xlsx` and updates `private_mapping.json`.
- `enrich.py`: Enriches anonymized data with:
  - Wikidata item lookup for vehicle models (QIDs, links to DBpedia/Wikipedia)
  - GeoNames lookup for client localities (coordinates, admin region, country)
  - Heuristic vehicle value estimation for Portugal
 Produces `data/ENRICHED.xlsx`.
- `post_enrich.py`: Computes ratios and labels for risk analysis, including `ORIGINAL_LTV`, `CURRENT_LTV`, contract status, duration, and simple engine/seats heuristics. Writes `data/ENRICHED_FINAL.xlsx`.
- `to_rdf.py`: Converts `ENRICHED_FINAL.xlsx` into RDF/Turtle using `rdflib`, mapping contracts, debts, debtors, vehicles, and external links. Outputs `ontology/dakg.ttl`.
- `gui.py`: Tkinter GUI to load `dakg.ttl` plus `ontology/risk.ttl`, assign fast risk levels, run OWL-RL reasoning (via `owlrl`), cache to `ontology/reasoned.ttl`, and run SPARQL queries interactively.
- `ontology/`: Turtle files for the base graph and risk ontology.
  - `dakg.ttl`: Generated instance data.
  - `risk.ttl`: Risk classes/axioms used by GUI reasoning.
  - `reasoned.ttl`: Cached, materialized graph produced by the GUI.
- `data/`: Input/output spreadsheets.
  - `cleaned/`: Cleaned per-file outputs and `ALL_CLEANED.xlsx`.
- `private_mapping.json`: The reversible mapping used for anonymization. Keep this file private.
- `requirements.txt`: Python dependencies.

## Setup

Requires Python 3.10+.

1) Create and activate a virtual environment, then install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2) Prepare `.env` with required secrets:

```env
# Used by anonimize.py to create deterministic, reversible pseudonyms
SECRET_SALT="your-long-random-secret"

# Used by enrich.py for GeoNames API lookups (free account)
GEONAMES_USERNAME="your_geonames_username"
```

3) Place source `.xlsx` files under `data/`.

## Running the Pipeline

Run each step in order. All scripts can be run directly with Python.

1) Clean raw files → `data/cleaned/ALL_CLEANED.xlsx`:

```bash
python clean.py
```

2) Anonymize sensitive fields → `data/ANONYMIZED.xlsx` (uses `.env` `SECRET_SALT`):

```bash
python anonimize.py
```

3) Enrich with Wikidata, GeoNames, and PT value heuristic → `data/ENRICHED.xlsx`:

```bash
python enrich.py
```

4) Post-process and compute risk metrics → `data/ENRICHED_FINAL.xlsx`:

```bash
python post_enrich.py
```

5) Convert to RDF/Turtle → `ontology/dakg.ttl`:

```bash
python to_rdf.py
```

## GUI: Reasoning and Queries

The GUI loads `ontology/dakg.ttl` and `ontology/risk.ttl`, assigns fast risk levels, runs OWL-RL reasoning, caches into `ontology/reasoned.ttl`, and lets you run SPARQL queries.

Launch the GUI:

```bash
python gui.py
```

Workflow in the GUI:

- Click “Reason” to load and materialize the graph (requires `owlrl`).
- Click “Query” to run SPARQL. Use premade queries or type your own; auto-prefix adds common prefixes.

## Troubleshooting

- Missing `SECRET_SALT` in `.env`: `anonimize.py` will error. Add it and retry.
- Missing `GEONAMES_USERNAME`: `enrich.py` will use a default; set yours to improve reliability.
- GUI “Reasoning failed”: ensure `ontology/dakg.ttl` exists and `owlrl` is installed.
