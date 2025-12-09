import pandas as pd
from datetime import datetime

INPUT_FILE = "data/ENRICHED.xlsx"
OUTPUT_FILE = "data/ENRICHED_FINAL.xlsx"


def calcular_duracao_contrato(row):
    try:
        data_inicio = pd.to_datetime(row["DataCto"], errors="coerce")
        data_fim = pd.to_datetime(row["DataFimCto"], errors="coerce")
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
    fim = pd.to_datetime(row["DataFimCto"], errors="coerce")

    if pd.isna(fim):
        return "Desconhecido"

    if fim < hoje:
        return "Concluído"
    else:
        return "Ativo"


def main():
    print(f"Loading {INPUT_FILE} ...")
    df = pd.read_excel(INPUT_FILE)

    print("Calculating DURACAO_CONTRATO...")
    df["DURACAO_CONTRATO_MESES"] = df.apply(calcular_duracao_contrato, axis=1)

    print("Inferring ENGINE_POWER...")
    df["ENGINE_POWER"] = df.apply(infer_engine_power, axis=1)

    print("Inferring NUMBER_OF_SEATS...")
    df["NUMBER_OF_SEATS"] = df.apply(infer_number_of_seats, axis=1)

    print("Determining STATUS_CONTRATO...")
    df["STATUS_CONTRATO"] = df.apply(determine_status_contrato, axis=1)

    print(f"Saving to {OUTPUT_FILE} ...")
    df.to_excel(OUTPUT_FILE, index=False)

    print("Done!")


if __name__ == "__main__":
    main()
