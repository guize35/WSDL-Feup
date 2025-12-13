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
    "CILINDRADA", "ANO_VIATURA", "LOCALIDADE_ACTUAL_CLIENTE", "Nr_moras"
]

# Columns to check for multi-person (any related parties)
multiperson_cols = [
    "NOME_CO_TITULAR", "ESTADO_CIVIL_CO_TITULAR",
    "NOME_GAR_1", "ESTADO_CIVIL_GAR_1",
    "NOME_GAR_2", "ESTADO_CIVIL_GAR_2",
    "NOME_GAR_3", "ESTADO_CIVIL_GAR_3",
    "NOME_GAR_4", "ESTADO_CIVIL_GAR_4"
]

# For summary features (treat all related parties as "guarantors")
related_party_name_cols = [
    "NOME_CO_TITULAR",
    "NOME_GAR_1", "NOME_GAR_2", "NOME_GAR_3", "NOME_GAR_4"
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

        # ---- Derived columns (computed from original df BEFORE column selection) ----

        # MultiPerson = 1 if any of the related-party fields exists
        existing_multiperson = [c for c in multiperson_cols if c in df.columns]
        if existing_multiperson:
            df["MultiPerson"] = df[existing_multiperson].apply(
                lambda row: 1 if any(is_filled(v) for v in row) else 0,
                axis=1
            )
        else:
            df["MultiPerson"] = 0

        # has_co_titular = 1 if NOME_CO_TITULAR filled
        if "NOME_CO_TITULAR" in df.columns:
            df["has_co_titular"] = df["NOME_CO_TITULAR"].apply(lambda x: 1 if is_filled(x) else 0)
        else:
            df["has_co_titular"] = 0

        # num_guarantors = count filled in (NOME_CO_TITULAR + NOME_GAR_1..4)
        existing_related_names = [c for c in related_party_name_cols if c in df.columns]
        if existing_related_names:
            df["num_guarantors"] = df[existing_related_names].apply(
                lambda row: sum(is_filled(v) for v in row),
                axis=1
            )
        else:
            df["num_guarantors"] = 0

        # ---- Select columns that exist in the file ----
        final_cols = keep_cols + ["MultiPerson", "has_co_titular", "num_guarantors"]
        final_existing = [c for c in final_cols if c in df.columns]
        df = df[final_existing]

        # ---- Remove rows where fewer than 2 of MARCA/MODELO/MATRICULA are filled ----
        existing_vehicle_cols = [c for c in vehicle_cols if c in df.columns]
        if existing_vehicle_cols:
            df["filled_count"] = df[existing_vehicle_cols].apply(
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

    if existing_dedupe_cols:
        combined = combined.drop_duplicates(subset=existing_dedupe_cols, keep="first")

    combined_output = os.path.join(OUTPUT_DIR, "ALL_CLEANED.xlsx")
    combined.to_excel(combined_output, index=False)

    print(f"\n✔ Combined (deduped) file saved: {combined_output}")

print("Done.")
