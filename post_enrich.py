import pandas as pd
from datetime import datetime

INPUT_FILE = "data/ENRICHED.xlsx"
OUTPUT_FILE = "data/ENRICHED_FINAL.xlsx"

# ----------------------------
# Tunable thresholds (report-friendly)
# ----------------------------
CURRENT_LTV_HIGH = 1.20   # TOTAL_DIVIDA / CAR_VALUE_EUR
CURRENT_LTV_LOW  = 0.80

ORIGINAL_LTV_BUMP = 1.10  # V_financiado / CAR_VALUE_EUR bumps risk

MORAS_HIGH = 3            # >= 3 late payments => bump risk
DUR_HIGH_MONTHS = 84      # >= 84 months => bump risk

DEBT_HIGH_EUR = 1000      # fallback if no car value
DEBT_LOW_EUR  = 250

# ----------------------------
# Helpers
# ----------------------------
def to_float(x):
    """Parse numbers robustly: '12.345,67', '12345.67', '338.72', etc."""
    if x is None:
        return None
    if isinstance(x, float) and pd.isna(x):
        return None

    s = str(x).strip()
    if s == "" or s.lower() in ("nan", "none"):
        return None

    s = s.replace("€", "").replace(" ", "")

    # If both '.' and ',' exist, assume '.' thousands and ',' decimal (PT style)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")

    try:
        return float(s)
    except:
        return None

def to_int(x):
    f = to_float(x)
    if f is None:
        return None
    try:
        return int(round(f))
    except:
        return None

def compute_ratio(numerator, denominator):
    n = to_float(numerator)
    d = to_float(denominator)
    if n is None or d is None or d <= 0:
        return None
    return n / d

# ----------------------------
# Existing derivations
# ----------------------------
def calcular_duracao_contrato(row):
    try:
        data_inicio = pd.to_datetime(row.get("DataCto"), errors="coerce")
        data_fim = pd.to_datetime(row.get("DataFimCto"), errors="coerce")
        if pd.isna(data_inicio) or pd.isna(data_fim):
            return None
        return (data_fim.year - data_inicio.year) * 12 + (data_fim.month - data_inicio.month)
    except:
        return None

def infer_engine_power(row):
    modelo = str(row.get("MODELO", "")).lower()

    if any(x in modelo for x in ["1.5", "1500"]):
        return "110 CV"
    if any(x in modelo for x in ["1.2", "1200"]):
        return "75 CV"
    if any(x in modelo for x in ["2.0", "2000"]):
        return "150 CV"

    return None

def infer_number_of_seats(row):
    modelo = str(row.get("MODELO", "")).lower()

    if "van" in modelo or "cargo" in modelo:
        return 2
    if "coupe" in modelo or "coupé" in modelo:
        return 4

    return 5

def determine_status_contrato(row):
    hoje = datetime.today()
    fim = pd.to_datetime(row.get("DataFimCto"), errors="coerce")

    if pd.isna(fim):
        return "Desconhecido"

    return "Concluído" if fim < hoje else "Ativo"

# ----------------------------
# Risk logic
# ----------------------------
def classify_risk(row):
    """
    Inputs:
      - TOTAL_DIVIDA (outstanding)
      - V_financiado (origination amount)
      - CAR_VALUE_EUR (heuristic)
      - STATUS_CONTRATO
      - DURACAO_CONTRATO_MESES
      - Nr_moras
    Outputs:
      - Low / Medium / High
      - Explanation string
    """
    debt = to_float(row.get("TOTAL_DIVIDA")) or 0.0
    loan = to_float(row.get("V_financiado"))
    car_value = to_float(row.get("CAR_VALUE_EUR"))

    current_ltv = row.get("CURRENT_LTV")
    original_ltv = row.get("ORIGINAL_LTV")

    moras = to_int(row.get("Nr_moras")) or 0
    dur = to_int(row.get("DURACAO_CONTRATO_MESES"))
    status = str(row.get("STATUS_CONTRATO", "")).strip().lower()

    # Base level: CURRENT_LTV if available, else fallback to debt size
    # level: 0=Low, 1=Medium, 2=High
    if current_ltv is not None:
        if current_ltv > CURRENT_LTV_HIGH:
            level = 2
        elif current_ltv < CURRENT_LTV_LOW:
            level = 0
        else:
            level = 1
        base = f"BaseCurrentLTV={current_ltv:.2f}"
    else:
        if debt > DEBT_HIGH_EUR:
            level = 2
        elif debt < DEBT_LOW_EUR:
            level = 0
        else:
            level = 1
        base = f"BaseDebt={debt:.2f}"

    bump_reasons = []

    # Bump if origination leverage was high
    if original_ltv is not None and original_ltv > ORIGINAL_LTV_BUMP:
        level += 1
        bump_reasons.append(f"HighOriginalLTV({original_ltv:.2f})")

    # Contract concluded but still has debt
    if status == "concluído" and debt > 0:
        level += 1
        bump_reasons.append("ExpiredWithDebt")

    # Many late payments
    if moras >= MORAS_HIGH:
        level += 1
        bump_reasons.append(f"ManyLatePayments({moras})")

    # Long duration
    if dur is not None and dur >= DUR_HIGH_MONTHS:
        level += 1
        bump_reasons.append(f"LongDuration({dur}m)")

    # Clamp
    level = max(0, min(2, level))
    label = ["Low", "Medium", "High"][level]

    explain = base
    if loan is not None:
        explain += f" | Loan={loan:.2f}"
    if car_value is not None:
        explain += f" | CarValue={car_value:.2f}"
    if bump_reasons:
        explain += " | +" + ",".join(bump_reasons)

    return label, explain

# ----------------------------
# Main
# ----------------------------
def main():
    print(f"Loading {INPUT_FILE} ...")
    df = pd.read_excel(INPUT_FILE, dtype=str)

    print("Calculating DURACAO_CONTRATO_MESES...")
    df["DURACAO_CONTRATO_MESES"] = df.apply(calcular_duracao_contrato, axis=1)

    print("Inferring ENGINE_POWER...")
    df["ENGINE_POWER"] = df.apply(infer_engine_power, axis=1)

    print("Inferring NUMBER_OF_SEATS...")
    df["NUMBER_OF_SEATS"] = df.apply(infer_number_of_seats, axis=1)

    print("Determining STATUS_CONTRATO...")
    df["STATUS_CONTRATO"] = df.apply(determine_status_contrato, axis=1)

    # Ratios
    print("Computing ORIGINAL_LTV (V_financiado / CAR_VALUE_EUR)...")
    df["ORIGINAL_LTV"] = df.apply(
        lambda r: compute_ratio(r.get("V_financiado"), r.get("CAR_VALUE_EUR")),
        axis=1
    )

    print("Computing CURRENT_LTV (TOTAL_DIVIDA / CAR_VALUE_EUR)...")
    df["CURRENT_LTV"] = df.apply(
        lambda r: compute_ratio(r.get("TOTAL_DIVIDA"), r.get("CAR_VALUE_EUR")),
        axis=1
    )

    # Risk
    print("Classifying RISK_LEVEL...")
    out = df.apply(classify_risk, axis=1, result_type="expand")
    df["RISK_LEVEL"] = out[0]
    df["RISK_EXPLAIN"] = out[1]

    print(f"Saving to {OUTPUT_FILE} ...")
    df.to_excel(OUTPUT_FILE, index=False)

    print("Done!")

if __name__ == "__main__":
    main()
