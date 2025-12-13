import pandas as pd
from rdflib import Graph, Namespace, URIRef, Literal
from rdflib.namespace import RDF, RDFS, XSD, FOAF, OWL
import urllib.parse

INPUT_XLSX = "data/ENRICHED_FINAL.xlsx"
OUTPUT_TTL = "ontology/dakg.ttl"

# ---- Namespaces ----
EX = Namespace("https://invisiblecloud.example/wsdl/dakg/")  # change if you want
SCHEMA = Namespace("https://schema.org/")
PROV = Namespace("http://www.w3.org/ns/prov#")
GEO = Namespace("http://www.w3.org/2003/01/geo/wgs84_pos#")

# Vehicle Ontology
VO = Namespace("http://ontology.eil.utoronto.ca/icity/Vehicle/1.2/")

# FIBO prefix
FIBO_DEBT = Namespace("https://spec.edmcouncil.org/fibo/ontology/FBC/DebtAndEquities/Debt/")

def is_blank(x) -> bool:
    if x is None:
        return True
    if isinstance(x, float) and pd.isna(x):
        return True
    s = str(x).strip()
    return s == "" or s.lower() in ("nan", "none")

def sanitize_uri(value: str) -> str:
    """Make a string safe to embed in a path segment of an IRI."""
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None
    s = s.replace(" ", "_")
    # quote everything that could break IRIs
    return urllib.parse.quote(s, safe="_-./")

def to_float_safe(x):
    if is_blank(x):
        return None
    s = str(x).strip().replace("€", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except:
        return None

def to_int_safe(x):
    f = to_float_safe(x)
    if f is None:
        return None
    try:
        return int(round(f))
    except:
        return None

def to_date_literal(x):
    # Excel dates may be "2023-03-08 00:00:00" – keep date only
    if is_blank(x):
        return None
    try:
        dt = pd.to_datetime(x, errors="coerce")
        if pd.isna(dt):
            return None
        return Literal(dt.date().isoformat(), datatype=XSD.date)
    except:
        return None

def uri_from_str(u):
    if is_blank(u):
        return None
    try:
        u = str(u).strip()
        if u.startswith("http://") or u.startswith("https://"):
            return URIRef(u)
        return None
    except:
        return None

def main():
    df = pd.read_excel(INPUT_XLSX, dtype=str)

    g = Graph()
    g.bind("ex", EX)
    g.bind("foaf", FOAF)
    g.bind("schema", SCHEMA)
    g.bind("prov", PROV)
    g.bind("geo", GEO)
    g.bind("owl", OWL)
    g.bind("vo", VO)
    g.bind("fibo-fbc-dae-debt", FIBO_DEBT)

    # A simple dataset provenance node
    dataset = EX["dataset/enriched_final"]
    g.add((dataset, RDF.type, PROV.Entity))
    g.add((dataset, RDFS.label, Literal("ENRICHED_FINAL.xlsx dataset", datatype=XSD.string)))

    for _, row in df.iterrows():
        # ----------------------------
        # Identifiers -> IRIs
        # ----------------------------
        debtor_id = row.get("COD_CLIENTE")
        contract_id = row.get("Contrato") or row.get("Cod_contrato")  # prefer Contract, fallback to code
        debt_id = row.get("Cod_contrato")
        vehicle_id = row.get("MATRICULA")

        if is_blank(debtor_id) or is_blank(contract_id) or is_blank(debt_id):
            # skip incomplete rows (should be rare)
            continue

        debtor = EX[f"debtor/{sanitize_uri(debtor_id)}"]
        contract = EX[f"contract/{sanitize_uri(contract_id)}"]
        debt = EX[f"debt/{sanitize_uri(debt_id)}"]

        # ----------------------------
        # Debtor (FOAF)
        # ----------------------------
        g.add((debtor, RDF.type, FOAF.Person))
        name = row.get("NOME_CLIENTE")
        if not is_blank(name):
            g.add((debtor, FOAF.name, Literal(name, datatype=XSD.string)))

        civil = row.get("ESTADO_CIVIL_CLIENTE")
        if not is_blank(civil):
            g.add((debtor, EX.civilStatus, Literal(civil, datatype=XSD.string)))

        # Location (GeoNames if present)
        geonames_uri = uri_from_str(row.get("GEONAMES_URI"))
        if geonames_uri:
            place = geonames_uri  # use canonical GeoNames IRI directly
            g.add((debtor, EX.hasLocation, place))
            g.add((place, RDF.type, SCHEMA.Place))

            loc_name = row.get("LOCALIDADE_ACTUAL_CLIENTE")
            if not is_blank(loc_name):
                g.add((place, SCHEMA.name, Literal(loc_name, datatype=XSD.string)))

            lat = to_float_safe(row.get("LAT"))
            lon = to_float_safe(row.get("LON"))
            if lat is not None:
                g.add((place, GEO.lat, Literal(lat, datatype=XSD.decimal)))
            if lon is not None:
                g.add((place, GEO.long, Literal(lon, datatype=XSD.decimal)))

            admin1 = row.get("ADMIN1")
            if not is_blank(admin1):
                g.add((place, EX.admin1, Literal(admin1, datatype=XSD.string)))

            country = row.get("COUNTRY")
            if not is_blank(country):
                g.add((place, EX.countryCode, Literal(country, datatype=XSD.string)))

        # ----------------------------
        # Contract + Debt (FIBO typing, EX properties)
        # ----------------------------
        g.add((contract, RDF.type, FIBO_DEBT.DebtInstrument))
        g.add((debt, RDF.type, FIBO_DEBT.Debt))

        g.add((debtor, EX.hasContract, contract))
        g.add((contract, EX.definesDebt, debt))
        g.add((debt, EX.obligor, debtor))

        # contract metadata
        negocio = row.get("Negocio")
        if not is_blank(negocio):
            g.add((contract, EX.businessType, Literal(negocio, datatype=XSD.string)))

        tipocontrato = row.get("TipoContrato")
        if not is_blank(tipocontrato):
            g.add((contract, EX.contractType, Literal(tipocontrato, datatype=XSD.string)))

        proposito = row.get("Proposito")
        if not is_blank(proposito):
            g.add((contract, EX.purpose, Literal(proposito, datatype=XSD.string)))

        start_date = to_date_literal(row.get("DataCto"))
        if start_date:
            g.add((contract, EX.startDate, start_date))

        end_date = to_date_literal(row.get("DataFimCto"))
        if end_date:
            g.add((contract, EX.endDate, end_date))

        prazo = to_int_safe(row.get("Prazo"))
        if prazo is not None:
            g.add((contract, EX.termMonths, Literal(prazo, datatype=XSD.integer)))

        status = row.get("STATUS_CONTRATO")
        if not is_blank(status):
            g.add((contract, EX.status, Literal(status, datatype=XSD.string)))

        # Financial amounts
        v_fin = to_float_safe(row.get("V_financiado"))
        if v_fin is not None:
            g.add((contract, EX.originalLoanAmountEur, Literal(v_fin, datatype=XSD.decimal)))

        entrada = to_float_safe(row.get("EntradaInicial"))
        if entrada is not None:
            g.add((contract, EX.downPaymentEur, Literal(entrada, datatype=XSD.decimal)))

        total_div = to_float_safe(row.get("TOTAL_DIVIDA"))
        if total_div is not None:
            g.add((debt, EX.outstandingAmountEur, Literal(total_div, datatype=XSD.decimal)))

        moras = to_int_safe(row.get("Nr_moras"))
        if moras is not None:
            g.add((debt, EX.latePaymentsCount, Literal(moras, datatype=XSD.integer)))

        # guarantor summary features
        has_co = to_int_safe(row.get("has_co_titular"))
        if has_co is not None:
            g.add((contract, EX.hasCoTitular, Literal(bool(has_co), datatype=XSD.boolean)))

        ng = to_int_safe(row.get("num_guarantors"))
        if ng is not None:
            g.add((contract, EX.numGuarantors, Literal(ng, datatype=XSD.integer)))

        mp = to_int_safe(row.get("MultiPerson"))
        if mp is not None:
            g.add((contract, EX.multiPerson, Literal(bool(mp), datatype=XSD.boolean)))

        # risk outputs
        dur = to_int_safe(row.get("DURACAO_CONTRATO_MESES"))
        if dur is not None:
            g.add((contract, EX.durationMonths, Literal(dur, datatype=XSD.integer)))

        orig_ltv = to_float_safe(row.get("ORIGINAL_LTV"))
        if orig_ltv is not None:
            g.add((contract, EX.originalLTV, Literal(orig_ltv, datatype=XSD.decimal)))

        cur_ltv = to_float_safe(row.get("CURRENT_LTV"))
        if cur_ltv is not None:
            g.add((contract, EX.currentLTV, Literal(cur_ltv, datatype=XSD.decimal)))

        risk = row.get("RISK_LEVEL")
        if not is_blank(risk):
            g.add((contract, EX.riskLevel, Literal(risk, datatype=XSD.string)))

        rex = row.get("RISK_EXPLAIN")
        if not is_blank(rex):
            g.add((contract, EX.riskExplain, Literal(rex, datatype=XSD.string)))

        g.add((debtor, RDF.type, EX.Debtor))
        g.add((contract, RDF.type, EX.Contract))
        g.add((debt, RDF.type, EX.Debt))

        # ----------------------------
        # Vehicle (VO + Schema)
        # ----------------------------
        if not is_blank(vehicle_id):
            vehicle = EX[f"vehicle/{sanitize_uri(vehicle_id)}"]
            g.add((vehicle, RDF.type, VO.Vehicle))
            g.add((vehicle, RDF.type, SCHEMA.Vehicle))
            g.add((vehicle, RDF.type, EX.Vehicle))

            brand = row.get("MARCA")
            if not is_blank(brand):
                g.add((vehicle, SCHEMA.brand, Literal(brand, datatype=XSD.string)))

            model = row.get("MODELO")
            if not is_blank(model):
                g.add((vehicle, SCHEMA.model, Literal(model, datatype=XSD.string)))

            year = to_int_safe(row.get("ANO_VIATURA"))
            if year is not None:
                g.add((vehicle, SCHEMA.vehicleModelDate, Literal(year, datatype=XSD.gYear)))

            cil = to_int_safe(row.get("CILINDRADA"))
            if cil is not None:
                g.add((vehicle, EX.engineDisplacementCc, Literal(cil, datatype=XSD.integer)))

            fuel = row.get("FUEL_TYPE")
            if not is_blank(fuel):
                g.add((vehicle, EX.fuelType, Literal(fuel, datatype=XSD.string)))

            doors = to_int_safe(row.get("NUM_DOORS"))
            if doors is not None:
                g.add((vehicle, EX.numDoors, Literal(doors, datatype=XSD.integer)))

            seats = to_int_safe(row.get("NUMBER_OF_SEATS"))
            if seats is not None:
                g.add((vehicle, EX.numSeats, Literal(seats, datatype=XSD.integer)))

            # heuristic value
            v = to_float_safe(row.get("CAR_VALUE_EUR"))
            if v is not None:
                g.add((vehicle, EX.estimatedValueEur, Literal(v, datatype=XSD.decimal)))

            vmin = to_float_safe(row.get("CAR_VALUE_MIN_EUR"))
            if vmin is not None:
                g.add((vehicle, EX.estimatedValueMinEur, Literal(vmin, datatype=XSD.decimal)))

            vmax = to_float_safe(row.get("CAR_VALUE_MAX_EUR"))
            if vmax is not None:
                g.add((vehicle, EX.estimatedValueMaxEur, Literal(vmax, datatype=XSD.decimal)))

            vmethod = row.get("CAR_VALUE_METHOD")
            if not is_blank(vmethod):
                g.add((vehicle, EX.valueMethod, Literal(vmethod, datatype=XSD.string)))

            # link vehicle to debtor/contract
            g.add((debtor, EX.ownsVehicle, vehicle))
            g.add((contract, EX.securedBy, vehicle))

            # external links (only if present)
            wd_uri = uri_from_str(row.get("WD_URI"))
            if wd_uri:
                g.add((vehicle, OWL.sameAs, wd_uri))

            dbp_uri = uri_from_str(row.get("DBPEDIA_URI"))
            if dbp_uri:
                g.add((vehicle, OWL.sameAs, dbp_uri))

            g.add((vehicle, PROV.wasDerivedFrom, dataset))

        # ----------------------------
        # Provenance for each contract row
        # ----------------------------
        g.add((contract, PROV.wasDerivedFrom, dataset))
        g.add((debt, PROV.wasDerivedFrom, dataset))
        g.add((debtor, PROV.wasDerivedFrom, dataset))

    g.serialize(destination=OUTPUT_TTL, format="turtle")
    print(f"✔ RDF written to: {OUTPUT_TTL}")

if __name__ == "__main__":
    main()