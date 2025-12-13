import pandas as pd
import hashlib
import json
import os
from dotenv import load_dotenv

INPUT_FILE = "data/cleaned/ALL_CLEANED.xlsx"
OUTPUT_FILE = "data/ANONYMIZED.xlsx"
MAPPING_FILE = "private_mapping.json"

load_dotenv()
SECRET_SALT = os.getenv("SECRET_SALT")


if not SECRET_SALT:
    raise ValueError("SECRET_SALT not found in .env file")

# Columns to anonymize
SENSITIVE_COLS = [
    "Cod_contrato",
    "Contrato",
    "COD_CLIENTE",
    "NOME_CLIENTE",
    "MATRICULA"
]

# Portuguese names for deterministic fake generation
PORTUGUESE_FIRST_NAMES = [
    "João","Miguel","Tiago","Francisco","Afonso","Diogo","Gonçalo","Martim","Pedro","Tomás",
    "Duarte","Rodrigo","Santiago","Lucas","Gabriel","Daniel","André","Rafael","Bruno","Carlos",
    "David","Eduardo","Filipe","Henrique","Hugo","Jorge","José","Leandro","Leonardo","Luís",
    "Manuel","Marco","Mário","Mateus","Nuno","Paulo","Ricardo","Rui","Samuel","Sérgio",
    "Simão","Vítor","Xavier","Alexandre","Artur","Bento","Caio","César","Domingos","Érico",
    "Estevão","Ivo","Joaquim","Lourenço","Mauro","Nélson","Orlando","Pablo","Quim","Rogério",
    "Teodoro","Ulisses","Valentim","Adriano","Álvaro","Ângelo","António","Armando","Augusto",
    "Benjamim","Bernardo","Breno","Camilo","Cláudio","Cristiano","Damião","Denis","Diego",
    "Emanuel","Eliseu","Emílio","Eurico","Fábio","Fausto","Flávio","Gaspar","Geraldo",
    "Gil","Guilherme","Hélio","Isac","Ismael","Jairo","Jaime","Jerónimo","Juliano","Júlio",
    "Lázaro","Lino","Lisandro","Magno","Marcos","Maurício","Nicolau","Otávio","Oziel","Paolo",
    "Plínio","Raimundo","Remy","Renato","Roberto","Romeu","Rubens","Sandro","Tadeu","Tancredo",
    "Tarcísio","Telmo","Timóteo","Valdir","Virgílio","Walter","Wagner","Yago","Yuri","Zacarias",

    # ---- Femininos ----
    "Adriana","Ana","Beatriz","Carolina","Catarina","Cláudia","Diana","Filipa","Helena","Inês",
    "Isabel","Joana","Larissa","Leonor","Luana","Madalena","Mafalda","Manuela","Mariana","Marta",
    "Patrícia","Paula","Rita","Rosa","Sara","Sofia","Teresa","Ágata","Alba","Alice","Amélia",
    "Aline","Amora","Andreia","Antónia","Aurora","Bárbara","Bianca","Bruna","Camila","Carina",
    "Carmina","Célia","Céu","Cíntia","Clara","Constança","Daniela","Débora","Eduarda","Elena",
    "Eliana","Elisa","Eloá","Emanuela","Emília","Estela","Eva","Fátima","Fernanda","Flávia",
    "Gabriela","Geovana","Gisele","Graça","Helena","Heloísa","Iara","Íris","Ivone","Jane",
    "Jéssica","Judite","Júlia","Karen","Karina","Larissa","Lígia","Lilian","Lívia","Lorena",
    "Lúcia","Luísa","Maíra","Manuela","Marcela","Márcia","Margarida","Maria","Marisa","Melissa",
    "Micaela","Miriam","Nádia","Natália","Nicole","Noemi","Olívia","Pérola","Priscila","Raquel",
    "Rebeca","Renata","Rute","Sabrina","Sandra","São","Sheila","Silvia","Stela","Tainá",
    "Tâmara","Tatiana","Vânia","Vera","Verônica","Vitória","Viviana","Yara","Yasmin","Zélia",

    # ---- Neutros / modernos / adicionais para completar 300 ----
    "Alexis","Amarílis","Angel","Ariel","Artemis","Atena","Bia","Carmo","Celeste","Cloe",
    "Dália","Dana","Eden","Eira","Elora","Esmeralda","Esther","Gaia","Gal","Indra",
    "Isaura","Jade","Kyra","Lara","Loren","Maya","Mel","Naomi","Nina","Oceana",
    "Paloma","Pandora","Quésia","Raven","Salomé","Samira","Siena","Taís","Uma","Valéria",
    "Zara","Zoe","Caetana","Amélia","Noa","Ícaro","Romea","Elis","Malu","Mavi"
]


PORTUGUESE_LAST_NAMES = [
    # Muito comuns
    "Silva","Santos","Ferreira","Pereira","Oliveira","Costa","Rodrigues","Martins","Jesus","Sousa",
    "Fernandes","Gonçalves","Gomes","Lopes","Marques","Alves","Almeida","Ribeiro","Pinto","Carvalho",
    "Teixeira","Moreira","Correia","Mendes","Nunes","Soares","Vieira","Monteiro","Cardoso","Rocha",
    "Coelho","Neves","Cruz","Cavalho","Reis","Batista","Antunes","Morais","Barros","Moura",
    "Vicente","Figueiredo","Melo","Freitas","Tavares","Castro","Simões","Azevedo","Faria","Andrade",

    # Frequência média
    "Amaral","Borges","Campos","Ramos","Torres","Pires","Miranda","Guerreiro","Domingues","Magalhães",
    "Henriques","Barbosa","Braga","Aguiar","Rochas","Valente","Garrido","Aragão","Neiva","Ventura",
    "Esteves","Lourenço","Brito","Prado","Xavier","Pacheco","Quaresma","Sequeira","Passos","Machado",
    "Macedo","Teles","Peixoto","Mota","Leal","Loureiro","Brandão","Meireles","Baptista","Queirós",
    "Melo","Godinho","Couto","Pinho","Dias","Serra","Serrano","Farias","Amorim","Almorim",

    # Menos comuns mas tradicionais
    "Caetano","Cordeiro","Falcão","Barata","Matias","Gouveia","Rosário","Mateus","Figueira","Laranjeira",
    "Faustino","Manso","Peralta","Vilela","Gaio","Canas","Pardal","Craveiro","Poupino","Saraiva",
    "Cadete","Gato","Sacadura","Marujo","Roxo","Távora","Gandra","Calado","Rolim","Lamas",
    "Quintela","Carriço","Mourato","Saramago","Bugalho","Mata","Valadão","Penedo","Pessanha","Lebre",
    "Rijo","Lameiras","Espadinha","Damas","Rebocho","Ervideira","Sanches","Pavão","Frota","Lacerda",

    # Raros / regionais / açorianos / transmontanos
    "Bacelar","Alvarenga","Varzim","Tavares","Vasques","Fonseca","Vidigal","Barroso","Brito","Matos",
    "Sousinho","Albergaria","Furquim","Lousada","Cardia","Ferraz","Rufino","Dionísio","Malheiro","Pavão",
    "Portela","Araújo","Lustosa","Carvalhosa","Vilar","Pinela","Palma","Bacalhau","Cachola","Bexiga",
    "Alpalhão","Almeida","Serôdio","Branquinho","Moitinho","Pedreira","Carapeto","Gadelho","Cachado","Malta",

    # Mais raros e modernos
    "Lamego","Calheiros","Barreira","Ferrão","Farrapo","Mirandela","Saturnino","Portocarreiro","Gaudêncio","Jordão",
    "Mascarenhas","Perdigão","Saramago","Fialho","Gorgulho","Robalo","Silvano","Vaz","Baleeiro","Lacerda",
    "Mendonça","Nogueira","Barragão","Marçal","Caldeira","Ferro","Raposo","Belchior","Bizarro","Arantes",
    "Trindade","Graça","Teotónio","Teixeira","Clemente","Modesto","Azenha","Cadima","Milhazes","Aragão",

    # Últimos 100 para garantir os 300
    "Pinto","Seabra","Fabião","Estrela","Alhandra","Vidal","Mandim","Pinheiro","Tibério","Amado",
    "Lobato","Lopes","Galvão","Taveira","Teixeira","Macieira","Paulino","Dias","Bugalho","Moutinho",
    "Cachina","Romão","Marinha","Brites","Marreiro","Calado","Trovão","Tempra","Pratas","Simão",
    "Salgado","Cunha","Sousa","Fragoso","Branco","Cancela","Vilarinho","Pimenta","Geraldes","Fialho",
    "Pavão","Ramires","Ascensão","Leitão","Faro","Carapuça","Fialho","Souto","Cabrita","Alvim",
    "Ulrich","Gandra","Porto","Viveiros","Caeiro","Soeiro","Serrano","Lapa","Vinhas","Espinha",
    "Valado","Junqueira","Ferro","Rego","Trigo","Romariz","Barreiros","Bugalho","Marado","Serrazina",
    "Torrão","Sancho","Vilhena","Mourinho","Marado","Resende","Almeida","Arnaut","Vidinha","Gaiola"
]


def load_mapping():
    """Load or initialize mapping file."""
    if os.path.exists(MAPPING_FILE):
        with open(MAPPING_FILE, "r") as f:
            return json.load(f)
    else:
        return {col: {} for col in SENSITIVE_COLS}


def save_mapping(mapping):
    """Write mapping to disk."""
    with open(MAPPING_FILE, "w") as f:
        json.dump(mapping, f, indent=2)


def stable_hash(text):
    """Return deterministic SHA256 hex."""
    return hashlib.sha256((SECRET_SALT + text).encode()).hexdigest()


def generate_fake_name(original_value):
    """Generate a deterministic fake Portuguese name."""
    h = stable_hash(original_value)

    # Convert hex blocks to integers
    first_idx = int(h[:2], 16) % len(PORTUGUESE_FIRST_NAMES)
    last_idx = int(h[2:4], 16) % len(PORTUGUESE_LAST_NAMES)

    return f"{PORTUGUESE_FIRST_NAMES[first_idx]} {PORTUGUESE_LAST_NAMES[last_idx]}"


def generate_pseudonym(col, original_value):
    """Generate reversible pseudonym (IDs)."""
    h = stable_hash(original_value)
    return f"{col[:3].upper()}_{h[:10]}"


def anonymize_value(col, value, mapping):
    """Return pseudonym for a value."""
    if value in mapping[col]:
        return mapping[col][value]

    # Special case: client name → fake Portuguese name
    if col == "NOME_CLIENTE":
        fake = generate_fake_name(value)
    else:
        fake = generate_pseudonym(col, value)

    mapping[col][value] = fake
    return fake


def anonymize_df(df, mapping):
    df = df.copy()
    for col in SENSITIVE_COLS:
        if col in df.columns:
            df[col] = df[col].astype(str).apply(
                lambda x: anonymize_value(col, x, mapping)
            )
    return df


def main():
    print(f"Loading {INPUT_FILE} ...")
    df = pd.read_excel(INPUT_FILE, dtype=str)

    print("Loading/creating mapping...")
    mapping = load_mapping()

    print("Anonymizing data...")
    df_anon = anonymize_df(df, mapping)

    print(f"Saving anonymized dataset to {OUTPUT_FILE}")
    df_anon.to_excel(OUTPUT_FILE, index=False)

    print("Saving mapping file (KEEP PRIVATE!)")
    save_mapping(mapping)

    print("✔ Done. Fully reversible pseudonymization complete.")


if __name__ == "__main__":
    main()
