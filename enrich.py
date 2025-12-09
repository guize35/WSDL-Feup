import time
import requests
import pandas as pd
import re

INPUT_FILE = "data/ANONYMIZED.xlsx"
OUTPUT_FILE = "data/ENRICHED.xlsx"

WIKIDATA_SEARCH_URL = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"

HEADERS = {
    "User-Agent": "wsdl-debtor-asset-kg/1.0 (https://github.com/SEU_USER/wsdl)"
}

_cache = {}

# Cleaning string columns
def clean_string_columns(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = (
                df[col]
                .astype(str)
                .str.strip() 
                .str.replace(r"\s+", " ", regex=True)
            )
    return df

# Clean 'diesel' from MODELO field
def clean_model_field(df: pd.DataFrame) -> pd.DataFrame:
    if "MODELO" in df.columns:
        df["MODELO"] = (
            df["MODELO"]
            .astype(str)
            .str.replace(r"\bdi[eai]*s[eai]*l\b", "", regex=True, flags=re.IGNORECASE)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
    return df

# Heuristic for fuel detection
def detect_fuel_type(brand: str, model: str) -> str:
    b = brand.lower()
    m = model.lower()

    if any(x in m for x in ["diesel", "dci", "tdi", "hdi", "cdti", "multijet", "d-4d"]):
        return "Diesel"
    if any(x in m for x in ["gasolina", "petrol", "tsi", "mpi", "fsi", "fire", "tce", "essence"]):
        return "Petrol"
    if any(x in m for x in ["hybrid", "hsd", "phev", "plug-in"]):
        return "Hybrid"
    if any(x in m for x in ["electric", "ev", "ze", "e-tech", "e-tron", "zoe"]):
        return "Electric"

    MODEL_FUEL_MAP = {
        "toyota auris": "Hybrid",
        "toyota auris touring sports": "Hybrid",
        "smart fortwo": "Petrol",
        "fiat punto": "Petrol",
        "fiat doblò": "Diesel",
        "renault clio": "Diesel",
        "renault megane": "Diesel",
        "ford focus": "Diesel",
        "skoda fabia": "Diesel",
    }

    norm = model.lower().strip()
    if norm in MODEL_FUEL_MAP:
        return MODEL_FUEL_MAP[norm]

    DIESEL_BRANDS = [
        "renault", "mercedes", "volkswagen",
        "ford", "skoda", "opel", "peugeot", "citroen"
    ]

    PETROL_BRANDS = ["fiat", "smart", "toyota", "nissan", "seat"]

    if b in DIESEL_BRANDS:
        return "Diesel"
    if b in PETROL_BRANDS:
        return "Petrol"

    if any(x in m for x in ["city", "compact", "micra", "punto", "up", "aygo"]):
        return "Petrol"

    return "Unknown"

# Model normalization
def normalize_model(brand: str, model: str) -> str:
    if not isinstance(brand, str):
        brand = ""
    if not isinstance(model, str):
        return ""

    brand_clean = brand.strip().title()
    m = model.lower()

    noise = [
        "diesel", "gasolina", "dci", "tdci", "tdi", "hdi", "cdi",
        "energy", "edc", "cv", "hp", "kw", "5p", "3p", "zoe",
        "tourer", "sport tourer", "sports tourer",
        "station", "break", "estate",
        "variant", "cw", "sport", "sports", "line", "amg", "business", "plus"
    ]
    for w in noise:
        m = m.replace(w, "")

    for r in [" iv", " iii", " ii", " vi", " v"]:
        m = m.replace(r, "")

    m = re.sub(r"[-()]+", " ", m)
    m = re.sub(r"\s+", " ", m).strip()

    b = brand_clean.lower()

    # BMW
    if b == "bmw":
        if "3" in m: return "BMW 3 Series"
        if "1" in m: return "BMW 1 Series"
        if "5" in m: return "BMW 5 Series"

    # Renault
    if b == "renault":
        if "clio" in m: return "Renault Clio"
        if "megane" in m: return "Renault Megane"
        if "captur" in m: return "Renault Captur"

    # Volkswagen
    if b == "volkswagen":
        if "golf" in m: return "Volkswagen Golf"
        if "polo" in m: return "Volkswagen Polo"

    # Mercedes
    if "mercedes" in b:
        if "c" in m and m.startswith("c "): return "Mercedes-Benz C-Class"
        if "cla" in m: return "Mercedes-Benz CLA"

    # Ford
    if b == "ford":
        if "focus" in m: return "Ford Focus"
        if "s max" in m or "smax" in m: return "Ford S-Max"

    # Fiat
    if b == "fiat":
        if "punto" in m: return "Fiat Punto"
        if "doblo" in m: return "Fiat Doblò"

    # Hyundai
    if b == "hyundai" and "i30" in m:
        return "Hyundai i30"

    # Toyota
    if b == "toyota" and "auris" in m:
        return "Toyota Auris"

    # Opel
    if b == "opel" and "astra" in m:
        return "Opel Astra"

    # Smart
    if b == "smart" and "fortwo" in m:
        return "Smart Fortwo"

    # Nissan
    if b == "nissan" and "micra" in m:
        return "Nissan Micra"

    # Fallback
    if not m:
        return brand_clean
    token = m.split(" ")[0].title()
    return f"{brand_clean} {token}"

# WIKIDATA SEARCH
def search_car_qid(brand: str, model: str) -> str | None:
    key = (brand.lower().strip(), model.lower().strip())

    if key in _cache and "qid" in _cache[key]:
        return _cache[key]["qid"]

    query = f"{brand} {model}".strip()
    params = {
        "action": "wbsearchentities",
        "language": "en",
        "format": "json",
        "type": "item",
        "search": query,
        "limit": 1,
    }

    try:
        resp = requests.get(WIKIDATA_SEARCH_URL, params=params, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        qid = data["search"][0]["id"] if data.get("search") else None
    except:
        qid = None

    if key not in _cache:
        _cache[key] = {}
    _cache[key]["qid"] = qid

    time.sleep(0.2)
    return qid

# FETCH CAR FROM WIKIDATA
def fetch_car_data(qid: str) -> dict:
    if not qid:
        return {}

    query = f"""
    PREFIX wd: <http://www.wikidata.org/entity/>
    PREFIX wdt: <http://www.wikidata.org/prop/direct/>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX schema: <http://schema.org/>

    SELECT ?car ?carLabel ?classLabel ?fuelLabel ?doors ?article
    WHERE {{
      BIND(wd:{qid} AS ?car)

      OPTIONAL {{ ?car wdt:P31 ?class . ?class rdfs:label ?classLabel FILTER(LANG(?classLabel)="en") }}
      OPTIONAL {{ ?car wdt:P618 ?fuel . ?fuel rdfs:label ?fuelLabel FILTER(LANG(?fuelLabel)="en") }}
      OPTIONAL {{ ?car wdt:P1106 ?doors }}
      OPTIONAL {{ ?article schema:about ?car ; schema:isPartOf <https://en.wikipedia.org/> }}

      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    LIMIT 1
    """

    try:
        resp = requests.get(
            WIKIDATA_SPARQL_URL,
            params={"query": query, "format": "json"},
            headers=HEADERS,
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
    except:
        return {}

    rows = data.get("results", {}).get("bindings", [])
    if not rows:
        return {}

    r = rows[0]
    val = lambda x: r[x]["value"] if x in r else None

    wikipedia_uri = val("article")
    dbpedia_uri = (
        wikipedia_uri.replace("https://en.wikipedia.org/wiki/", "http://dbpedia.org/resource/")
        if wikipedia_uri else None
    )

    return {
        "WD_QID": qid,
        "WD_URI": val("car"),
        "DBPEDIA_URI": dbpedia_uri,
        "VEHICLE_CLASS": val("classLabel"),
        "FUEL_TYPE": val("fuelLabel"),
        "NUM_DOORS": val("doors"),
    }

# FALLBACK FINAL
def apply_fallback(info: dict, brand: str, raw_model: str) -> dict:
    m = raw_model.lower()

    # Vehicle class fallback
    if not info.get("VEHICLE_CLASS"):
        if "cargo" in m or "van" in m:
            info["VEHICLE_CLASS"] = "Light Commercial Vehicle"
        else:
            info["VEHICLE_CLASS"] = "Passenger Car"

    # Fuel type fallback (aggressive heurística)
    info["FUEL_TYPE"] = detect_fuel_type(brand, raw_model)

    # Doors fallback
    if not info.get("NUM_DOORS"):
        info["NUM_DOORS"] = 3 if any(x in m for x in ["coupe", "coupé", "3p"]) else 5

    return info

# PROCESS ROW
def enrich_row(row: pd.Series) -> pd.Series:
    brand = str(row.get("MARCA", "")).strip()
    raw_model = str(row.get("MODELO", "")).strip()
    model = normalize_model(brand, raw_model)

    qid = search_car_qid(brand, model)

    if qid:
        key = (brand.lower(), model.lower())
        if key in _cache and "extra" in _cache[key]:
            info = _cache[key]["extra"]
        else:
            info = fetch_car_data(qid)
            _cache.setdefault(key, {})["extra"] = info
    else:
        info = {
            "WD_QID": None,
            "WD_URI": None,
            "DBPEDIA_URI": None,
            "VEHICLE_CLASS": None,
            "FUEL_TYPE": None,
            "NUM_DOORS": None,
        }

    info = apply_fallback(info, brand, raw_model)

    for k, v in info.items():
        row[k] = v

    return row

# MAIN
def main():
    print(f"Loading {INPUT_FILE} ...")
    df = pd.read_excel(INPUT_FILE)

    print("Cleaning string columns...")
    df = clean_string_columns(df)

    for col in [
        "WD_QID", "WD_URI", "DBPEDIA_URI",
        "VEHICLE_CLASS", "FUEL_TYPE", "NUM_DOORS",
    ]:
        if col not in df.columns:
            df[col] = None

    print(f"{len(df)} rows found. Enriching...")
    df = df.apply(enrich_row, axis=1)

    print("Removing 'diesel' from MODELO...")
    df = clean_model_field(df)

    print(f"Saving to {OUTPUT_FILE} ...")
    df.to_excel(OUTPUT_FILE, index=False)
    print("Done!")


if __name__ == "__main__":
    main()
