import os
import pandas as pd

DATA_DIR = "data/"
OUTPUT_DIR = "data/cleaned/"

# Ensure output folder exists
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Columns to KEEP
keep_cols = [
    "Negocio", "Cod_contrato", "TipoContrato", "Contrato", "Proposito", "DataCto",
    "Prazo", "DataFimCto", "V_financiado", "EntradaInicial",
    "COD_CLIENTE", "NOME_CLIENTE", "ESTADO_CIVIL_CLIENTE",
    "TOTAL_DIVIDA", "MARCA", "MODELO", "MATRICULA",
    "CILINDRADA", "ANO_VIATURA"
]

# Columns to check for multi-person
multiperson_cols = [
    "NOME_CO_TITULAR", "ESTADO_CIVIL_CO_TITULAR",
    "NOME_GAR_1", "ESTADO_CIVIL_GAR_1",
    "NOME_GAR_2", "ESTADO_CIVIL_GAR_2",
    "NOME_GAR_3", "ESTADO_CIVIL_GAR_3",
    "NOME_GAR_4", "ESTADO_CIVIL_GAR_4"
]

vehicle_cols = ["MARCA", "MODELO", "MATRICULA"]

def is_filled(x):
    return pd.notna(x) and str(x).strip() != ""

all_dfs = []  # store cleaned dataframes for concatenation

for file in os.listdir(DATA_DIR):
    if file.endswith(".xlsx"):
        filepath = os.path.join(DATA_DIR, file)
        print(f"Processing {file}...")

        df = pd.read_excel(filepath, dtype=str)

        # Add MultiPerson column
        df["MultiPerson"] = df[multiperson_cols].apply(
            lambda row: 1 if any(is_filled(v) for v in row) else 0,
            axis=1
        )

        # Select columns that exist in the file
        final_cols = keep_cols + ["MultiPerson"]
        final_existing = [c for c in final_cols if c in df.columns]
        df = df[final_existing]

        # Remove rows where fewer than 2 of MARCA/MODELO/MATRICULA are filled
        df["filled_count"] = df[vehicle_cols].apply(
            lambda row: sum(is_filled(v) for v in row),
            axis=1
        )
        df = df[df["filled_count"] >= 2].drop(columns=["filled_count"])

        # Save individual cleaned file
        output_path = os.path.join(OUTPUT_DIR, file)
        df.to_excel(output_path, index=False)

        # Store for final concatenation
        all_dfs.append(df)

        print(f"Saved cleaned: {output_path}")

# Concatenate all files
if all_dfs:
    combined = pd.concat(all_dfs, ignore_index=True)

    # Remove duplicates based on these columns
    dedupe_cols = ["Negocio", "Cod_contrato", "TipoContrato", "Contrato"]
    existing_dedupe_cols = [c for c in dedupe_cols if c in combined.columns]

    combined = combined.drop_duplicates(subset=existing_dedupe_cols, keep="first")

    combined_output = os.path.join(OUTPUT_DIR, "ALL_CLEANED.xlsx")
    combined.to_excel(combined_output, index=False)

    print(f"\n✔ Combined (deduped) file saved: {combined_output}")


print("Done.")
