import os
import math
import pandas as pd
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, RDFS, XSD
import urllib.parse
import re
from datetime import datetime


INPUT_FILE = "data/ENRICHED_FINAL.xlsx"
OUTPUT_TTL = "rdf/graph.ttl"
OUTPUT_NT = "rdf/graph.nt"

BASE_URI = "http://example.org/debtors-kg/"

COL_DEBTOR_ID = "COD_CLIENTE"
COL_DEBTOR_NAME = "NOME_CLIENTE"

COL_DEBT_ID = "Cod_contrato"
COL_TOTAL_DEBT = "TOTAL_DIVIDA"

COL_VEHICLE_ID = "MATRICULA"
COL_VEHICLE_BRAND = "MARCA"
COL_VEHICLE_MODEL = "MODELO"

COL_FUEL_TYPE = "FUEL_TYPE"

COL_CONTRACT_START = "DataCto"
COL_CONTRACT_END = "DataFimCto"

EX = Namespace(BASE_URI)
FOAF = Namespace("http://xmlns.com/foaf/0.1/")
SCHEMA = Namespace("http://schema.org/")
FIBO = Namespace("https://spec.edmcouncil.org/fibo/ontology/IND/Debt/")
VEH = Namespace("http://purl.org/vehicle/")


def safe_str(x):
    if x is None:
        return None
    if isinstance(x, float) and math.isnan(x):
        return None
    s = str(x).strip()
    return s or None


def sanitize_uri(value: str) -> str:
    """
    Remove spaces and invalid characters for use in URIs.
    """
    if value is None:
        return None

    value = value.strip()
    value = value.replace(" ", "_")
    return urllib.parse.quote(value)


def make_debtor_uri(debtor_id: str) -> URIRef:
    return EX[f"debtor/{sanitize_uri(debtor_id)}"]


def make_debt_uri(debt_id: str) -> URIRef:
    return EX[f"debt/{sanitize_uri(debt_id)}"]


def make_vehicle_uri(vehicle_id: str) -> URIRef:
    return EX[f"vehicle/{sanitize_uri(vehicle_id)}"]


def add_literal_if_not_none(g: Graph, subject: URIRef, predicate: URIRef, value, datatype=None):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return
    if datatype:
        g.add((subject, predicate, Literal(value, datatype=datatype)))
    else:
        g.add((subject, predicate, Literal(value)))


def fix_date(d):
    """
    Fix dates in multiple formats. Returns string YYYY-MM-DD or None.
    - Accepts strings such as "2022-05", "2022-05-??", "2022/05", "2022"
    - Cleans up spaces, line breaks, and strange characters
    - If unable to convert, returns None
    """

    if d is None or pd.isna(d):
        return None

    if hasattr(d, "year"):
        return d.date().isoformat()

    s = str(d).strip()
    s = s.replace("\\n", "").replace("\n", "").strip()

    match_full = re.fullmatch(r"(\d{4})[-/](\d{2})[-/](\d{2})", s)
    if match_full:
        year, month, day = match_full.groups()
        try:
            datetime(int(year), int(month), int(day))
            return f"{year}-{month}-{day}"
        except ValueError:
            try:
                datetime(int(year), int(month), 1)
                return f"{year}-{month}-01"
            except ValueError:
                return None

    match_ym = re.fullmatch(r"(\d{4})[-/](\d{2})", s)
    if match_ym:
        year, month = match_ym.groups()
        try:
            datetime(int(year), int(month), 1)
            return f"{year}-{month}-01"
        except ValueError:
            return None

    match_y = re.fullmatch(r"(\d{4})", s)
    if match_y:
        return None

    return None


def main():
    os.makedirs("rdf", exist_ok=True)
    os.makedirs("rdf/sparql", exist_ok=True)

    df = pd.read_excel(INPUT_FILE)

    g = Graph()
    g.bind("ex", EX)
    g.bind("foaf", FOAF)
    g.bind("schema", SCHEMA)
    g.bind("fibo", FIBO)
    g.bind("veh", VEH)

    for idx, row in df.iterrows():

        debtor_id = safe_str(row.get(COL_DEBTOR_ID))
        debt_id = safe_str(row.get(COL_DEBT_ID))
        vehicle_id = safe_str(row.get(COL_VEHICLE_ID))

        if debtor_id is None:
            continue

        debtor_uri = make_debtor_uri(debtor_id)
        g.add((debtor_uri, RDF.type, EX.Debtor))
        g.add((debtor_uri, RDF.type, FOAF.Person))

        debtor_name = safe_str(row.get(COL_DEBTOR_NAME))
        add_literal_if_not_none(g, debtor_uri, FOAF.name, debtor_name)

        if debt_id is not None:
            debt_uri = make_debt_uri(debt_id)
            g.add((debt_uri, RDF.type, EX.Debt))
            g.add((debt_uri, RDF.type, FIBO.DebtInstrument))

            g.add((debtor_uri, EX.hasDebt, debt_uri))

            total_debt = row.get(COL_TOTAL_DEBT)
            add_literal_if_not_none(g, debt_uri, EX.debtValue, total_debt, XSD.decimal)

            start = fix_date(row.get(COL_CONTRACT_START))
            end = fix_date(row.get(COL_CONTRACT_END))

            if start:
                g.add((debt_uri, SCHEMA.startDate, Literal(start, datatype=XSD.date)))
            if end:
                g.add((debt_uri, SCHEMA.endDate, Literal(end, datatype=XSD.date)))

        if vehicle_id is not None:
            vehicle_uri = make_vehicle_uri(vehicle_id)

            g.add((vehicle_uri, RDF.type, EX.Vehicle))
            g.add((vehicle_uri, RDF.type, EX.Asset))
            g.add((vehicle_uri, RDF.type, SCHEMA.Vehicle))
            g.add((vehicle_uri, RDF.type, VEH.Vehicle))

            g.add((debtor_uri, EX.ownsAsset, vehicle_uri))
            g.add((debtor_uri, EX.hasVehicle, vehicle_uri))

            add_literal_if_not_none(g, vehicle_uri, SCHEMA.brand, safe_str(row.get(COL_VEHICLE_BRAND)))
            add_literal_if_not_none(g, vehicle_uri, SCHEMA.model, safe_str(row.get(COL_VEHICLE_MODEL)))
            add_literal_if_not_none(g, vehicle_uri, EX.fuelType, safe_str(row.get(COL_FUEL_TYPE)))

    g.serialize(destination=OUTPUT_TTL, format="turtle")
    g.serialize(destination=OUTPUT_NT, format="nt")

    print(f"RDF generated successfully! {len(g)} triples created.")
    print(f"TTL: {OUTPUT_TTL}")
    print(f"NT:  {OUTPUT_NT}")


if __name__ == "__main__":
    main()