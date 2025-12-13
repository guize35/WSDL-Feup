import time
import requests
import pandas as pd
import re
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ----------------------------
# Config
# ----------------------------

# GeoNames
GEONAMES_USERNAME = os.getenv("GEONAMES_USERNAME", "up202004846")
GEONAMES_SEARCH_JSON = "http://api.geonames.org/searchJSON"

INPUT_FILE = "data/ANONYMIZED.xlsx"
OUTPUT_FILE = "data/ENRICHED.xlsx"

# Wikidata
WIKIDATA_SEARCH_URL = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"

HEADERS = {
    "User-Agent": "wsdl-debtor-asset-kg/1.0 (https://github.com/SEU_USER/wsdl)"
}

_cache = {}
_geocache = {}

# ----------------------------
# Helpers
# ----------------------------
def is_blank(x) -> bool:
    return x is None or (isinstance(x, float) and pd.isna(x)) or str(x).strip() == ""

def to_int_safe(x):
    try:
        if is_blank(x):
            return None
        return int(float(str(x).strip()))
    except:
        return None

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

# ----------------------------
# Fuel heuristic
# ----------------------------
def detect_fuel_type(brand: str, model: str) -> str:
    b = (brand or "").lower()
    m = (model or "").lower()

    if any(x in m for x in ["diesel", "dci", "tdi", "hdi", "cdti", "multijet", "d-4d"]):
        return "Diesel"
    if any(x in m for x in ["gasolina", "petrol", "tsi", "mpi", "fsi", "fire", "tce", "essence"]):
        return "Petrol"
    if any(x in m for x in ["hybrid", "hsd", "phev", "plug-in"]):
        return "Hybrid"
    if any(x in m for x in ["electric", "ev", "ze", "e-tech", "e-tron", "zoe"]):
        return "Electric"

    # brand tendencies (rough)
    if b in ["renault", "mercedes", "volkswagen", "ford", "skoda", "opel", "peugeot", "citroen", "fiat"]:
        return "Diesel"
    return "Unknown"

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


# ----------------------------
# PT Heuristic Market Value
# ----------------------------
# New-price bands proxy for Portugal (very rough; used for approximation)
BRAND_NEW_PRICE_BANDS_EUR = {
    # Premium / luxury
    "mercedes": (40000, 100000),
    "bmw": (40000, 100000),
    "audi": (35000, 95000),
    "porsche": (80000, 250000),
    "land rover": (50000, 130000),
    "jaguar": (45000, 120000),

    # Upper mainstream / tech
    "volkswagen": (20000, 60000),
    "tesla": (40000, 80000),
    "volvo": (35000, 75000),

    # Mainstream
    "renault": (15000, 60000),
    "peugeot": (16000, 55000),
    "citroen": (15000, 50000),
    "opel": (17000, 45000),
    "ford": (17000, 50000),
    "seat": (16000, 45000),
    "skoda": (17000, 50000),
    "toyota": (18000, 60000),
    "nissan": (17000, 50000),
    "hyundai": (17000, 55000),
    "kia": (17000, 55000),
    "mazda": (20000, 60000),

    # Budget
    "fiat": (14000, 40000),
    "dacia": (12000, 25000),
    "smart": (15000, 30000),
}

def brand_key(brand: str) -> str:
    b = (brand or "").strip().lower()
    b = re.sub(r"\s+", " ", b)
    # unify common variants
    if "mercedes" in b:
        return "mercedes"
    if b in ["vw"]:
        return "volkswagen"
    if "land rover" in b:
        return "land rover"
    return b

def depreciation_multiplier(age_years: int) -> float:
    """
    Rough depreciation curve:
      0y: ~1.00
      1y: 0.82
      2y: 0.72
      3y: 0.64
      4y: 0.57
      5y: 0.51
      6y: 0.46
      7y: 0.42
      8y: 0.38
      9y: 0.35
      10y:0.32
      12y:0.27
      15y:0.22
      18y:0.18
      20y:0.15
    """
    if age_years <= 0: return 1.00
    if age_years == 1: return 0.82
    if age_years == 2: return 0.72
    if age_years == 3: return 0.64
    if age_years == 4: return 0.57
    if age_years == 5: return 0.51
    if age_years == 6: return 0.46
    if age_years == 7: return 0.42
    if age_years == 8: return 0.38
    if age_years == 9: return 0.35
    if age_years == 10: return 0.32
    if age_years <= 12: return 0.27
    if age_years <= 15: return 0.22
    if age_years <= 18: return 0.18
    return 0.15

def estimate_car_value_pt(brand: str, raw_model: str, year: int | None,
                          vehicle_class: str | None, fuel_type: str | None,
                          num_doors: str | None) -> dict:
    """
    Returns dict with:
      CAR_VALUE_EUR, CAR_VALUE_MIN_EUR, CAR_VALUE_MAX_EUR, CAR_VALUE_METHOD
    """
    bk = brand_key(brand)
    low, high = BRAND_NEW_PRICE_BANDS_EUR.get(bk, (16000, 45000))  # default mainstream band
    midpoint = (low + high) / 2.0

    current_year = datetime.now().year
    if year is None or year < 1980 or year > current_year:
        # unknown year -> assume 8 years old typical
        age = 8
    else:
        age = max(0, current_year - year)

    mult = depreciation_multiplier(age)

    # class adjustment (LCV tends to retain value a bit, but varies)
    cls = (vehicle_class or "").lower()
    class_adj = 1.00
    if "light commercial" in cls or "commercial" in cls or "van" in (raw_model or "").lower() or "cargo" in (raw_model or "").lower():
        class_adj = 1.08  # small uplift

    # fuel adjustment (Portugal-ish, rough)
    fuel = (fuel_type or "").lower()
    fuel_adj = 1.00
    if "electric" in fuel:
        fuel_adj = 1.12
    elif "hybrid" in fuel:
        fuel_adj = 1.08
    elif "diesel" in fuel:
        fuel_adj = 0.98
    elif "petrol" in fuel or "gas" in fuel:
        fuel_adj = 1.00

    # doors adjustment (tiny)
    doors_adj = 1.00
    try:
        d = int(float(num_doors)) if not is_blank(num_doors) else None
    except:
        d = None
    if d == 3:
        doors_adj = 0.97

    # final estimate
    est = midpoint * mult * class_adj * fuel_adj * doors_adj

    # clamp: never below 800€ / never above 65% of new midpoint (for older cars)
    est = max(800.0, est)

    # create a band +/- 20% (for report: “uncertainty interval”)
    est_min = est * 0.80
    est_max = est * 1.20

    return {
        "CAR_VALUE_EUR": round(est, 2),
        "CAR_VALUE_MIN_EUR": round(est_min, 2),
        "CAR_VALUE_MAX_EUR": round(est_max, 2),
        "CAR_VALUE_METHOD": "PT_HEURISTIC_V1",
    }

# ----------------------------
# Wikidata search/fetch
# ----------------------------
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
    except Exception:
        qid = None

    _cache.setdefault(key, {})["qid"] = qid
    time.sleep(0.2)
    return qid

def fetch_car_data(qid: str) -> dict:
    if not qid:
        return {}

    query = f"""
    PREFIX wd: <http://www.wikidata.org/entity/>
    PREFIX wdt: <http://www.wikidata.org/prop/direct/>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX schema: <http://schema.org/>

    SELECT ?car ?classLabel ?fuelLabel ?doors ?article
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
    except Exception:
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
        "FUEL_TYPE_WD": val("fuelLabel"),
        "NUM_DOORS": val("doors"),
    }

def apply_vehicle_fallback(info: dict, brand: str, raw_model: str) -> dict:
    m = (raw_model or "").lower()

    if not info.get("VEHICLE_CLASS"):
        if "cargo" in m or "van" in m:
            info["VEHICLE_CLASS"] = "Light Commercial Vehicle"
        else:
            info["VEHICLE_CLASS"] = "Passenger Car"

    # use WD fuel if present, else heuristic
    if not info.get("FUEL_TYPE_WD"):
        info["FUEL_TYPE_WD"] = detect_fuel_type(brand, raw_model)

    if not info.get("NUM_DOORS"):
        info["NUM_DOORS"] = 3 if any(x in m for x in ["coupe", "coupé", "3p"]) else 5

    return info

# ----------------------------
# GeoNames
# ----------------------------
def geonames_lookup(localidade: str) -> dict:
    if is_blank(localidade):
        return {}

    key = str(localidade).strip().lower()
    if key in _geocache:
        return _geocache[key]

    params = {
        "q": str(localidade).strip(),
        "country": "PT",
        "maxRows": 1,
        "featureClass": "P",
        "fuzzy": 0.8,
        "username": GEONAMES_USERNAME,
    }

    try:
        r = requests.get(GEONAMES_SEARCH_JSON, params=params, headers=HEADERS, timeout=30)
        r.raise_for_status()
        data = r.json()
        rows = data.get("geonames", [])
        if not rows:
            _geocache[key] = {}
            return {}
        g = rows[0]
        gid = g.get("geonameId")
        out = {
            "GEONAMES_ID": gid,
            "GEONAMES_URI": f"http://sws.geonames.org/{gid}/" if gid else None,
            "LAT": g.get("lat"),
            "LON": g.get("lng"),
            "ADMIN1": g.get("adminName1"),
            "COUNTRY": g.get("countryCode"),
        }
        _geocache[key] = out
        return out
    except Exception:
        _geocache[key] = {}
        return {}

# ----------------------------
# Row enrichment
# ----------------------------
def enrich_row(row: pd.Series) -> pd.Series:
    brand = str(row.get("MARCA", "")).strip()
    raw_model = str(row.get("MODELO", "")).strip()
    year = to_int_safe(row.get("ANO_VIATURA"))

    # --- Wikidata ---
    model_for_search = normalize_model(brand, raw_model)
    qid = search_car_qid(brand, model_for_search)

    info = {}
    if qid:
        key = (brand.lower(), model_for_search.lower())
        if key in _cache and "extra" in _cache[key]:
            info = _cache[key]["extra"]
        else:
            info = fetch_car_data(qid)
            _cache.setdefault(key, {})["extra"] = info

    info = {
        "WD_QID": info.get("WD_QID", qid),
        "WD_URI": info.get("WD_URI"),
        "DBPEDIA_URI": info.get("DBPEDIA_URI"),
        "VEHICLE_CLASS": info.get("VEHICLE_CLASS"),
        "FUEL_TYPE": info.get("FUEL_TYPE_WD"),
        "NUM_DOORS": info.get("NUM_DOORS"),
    }
    info = apply_vehicle_fallback(info, brand, raw_model)

    for k, v in info.items():
        row[k] = v

    # --- PT heuristic value ---
    val = estimate_car_value_pt(
        brand=brand,
        raw_model=raw_model,
        year=year,
        vehicle_class=row.get("VEHICLE_CLASS"),
        fuel_type=row.get("FUEL_TYPE"),
        num_doors=row.get("NUM_DOORS"),
    )
    for k, v in val.items():
        row[k] = v

    # --- GeoNames ---
    loc = row.get("LOCALIDADE_ACTUAL_CLIENTE", None)
    geo = geonames_lookup(loc)
    for k, v in geo.items():
        row[k] = v

    return row

# ----------------------------
# Main
# ----------------------------
def main():
    print(f"Loading {INPUT_FILE} ...")
    df = pd.read_excel(INPUT_FILE)

    print("Cleaning string columns...")
    df = clean_string_columns(df)

    ensure_cols = [
        # linked data
        "WD_QID", "WD_URI", "DBPEDIA_URI",
        "VEHICLE_CLASS", "FUEL_TYPE", "NUM_DOORS",
        # geonames
        "GEONAMES_ID", "GEONAMES_URI", "LAT", "LON", "ADMIN1", "COUNTRY",
        # value
        "CAR_VALUE_EUR", "CAR_VALUE_MIN_EUR", "CAR_VALUE_MAX_EUR", "CAR_VALUE_METHOD",
    ]
    for c in ensure_cols:
        if c not in df.columns:
            df[c] = None

    print(f"{len(df)} rows found. Enriching (Wikidata + GeoNames + PT value heuristic)...")
    df = df.apply(enrich_row, axis=1)

    print("Removing 'diesel' from MODELO...")
    df = clean_model_field(df)

    print(f"Saving to {OUTPUT_FILE} ...")
    df.to_excel(OUTPUT_FILE, index=False)
    print("Done!")

if __name__ == "__main__":
    main()
