# %% [markdown]
# # Préparation du système de santé camerounais à la COVID-19
# ## Étape 1 : restructuration de la base NRD (régions et districts)
#
# Le formulaire Kobo a été conçu avec un seul bras pour tous les répondants.
# Ce script reconstruit la structure prévue par le protocole :
# une ligne par structure (1 délégation régionale par région, 1 district = 1 ligne).
#
# Décisions validées par l'utilisateur (21/12/2026) :
#   a) exclure les répondants du bras « District » dont la fonction relève d'une formation sanitaire ;
#   b) un seul répondant par district : le chef de district en priorité ;
#   c) 9 délégations régionales : le Sud-Ouest n'a pas de répondant régional, le Data Manager de l'Est est écarté.

# %% 1. Bibliothèques et chemins
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

DOSSIER = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
FICHIER_NRD = DOSSIER / "donnees" / "National__Regional_and_District_Data.xlsx"

# %% 2. Chargement et consentement
nrd = pd.read_excel(FICHIER_NRD)
col_consent = nrd.columns[2]
nrd = nrd[nrd[col_consent] == "Yes"].reset_index(drop=True)
print("Soumissions NRD avec consentement :", len(nrd))
print(nrd["Health pyramid level"].value_counts().to_dict())

# %% 3. Normalisation des noms de district et des fonctions
def normaliser(texte):
    """Minuscules, sans accents ni espaces ni ponctuation (ex. 'MAROUA 2' -> 'maroua2')."""
    texte = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", texte)

nrd["district_norm"] = nrd["district"].map(normaliser)
nrd["fonction_norm"] = nrd["Function"].astype(str).str.strip().str.lower()

# %% 4. Décision a) : repérer les profils de formation sanitaire dans le bras District
MOTIF_FOSA = r"direct|surveillant|discipline|technicien|consultant|^sg$"
est_district = nrd["Health pyramid level"] == "District"
nrd["profil_fosa"] = est_district & nrd["fonction_norm"].str.contains(MOTIF_FOSA)

print("Profils FOSA exclus du bras District :", nrd["profil_fosa"].sum())
print(nrd.loc[nrd["profil_fosa"], "fonction_norm"].value_counts().to_string())

nrd = nrd[~nrd["profil_fosa"]].copy()

# %% 5. Décision c) : délégations régionales
# L'export contient 2 répondants régionaux pour l'Est (Coordonnateur CERPLE, Data Manager)
# et aucun pour le Sud-Ouest. Décision c) : on garde le coordonnateur CERPLE de l'Est,
# on écarte le Data Manager ; le Sud-Ouest reste sans délégation régionale (limite signalée).
regional = nrd[nrd["Health pyramid level"] == "Regional"].copy()
regional = regional[~((regional["region"] == "East") & (regional["fonction_norm"] == "data manager"))]
print("Délégations régionales retenues :", len(regional))
print("Régions sans répondant régional :",
      sorted(set(nrd["region"].unique()) - set(regional["region"])))

# %% 6. Décision b) : un répondant par district, chef de district en priorité
# Rang 1 : chef de district (DMO, CHD, CDS, chef de district, district medical officer...)
# Rang 2 : chef de bureau santé (CBH, CBS)
# Rang 3 : point focal surveillance
# Rang 4 : gestion des données et autres
def rang_fonction(f):
    if re.search(r"dmo|chd|^cds|chef d[eu] district|chief of health district|district medical|district manager", f):
        return 1
    if re.search(r"cbh|cbs|bureau", f):
        return 2
    if "surveillance" in f:
        return 3
    return 4

district = nrd[nrd["Health pyramid level"] == "District"].copy()
district["rang"] = district["fonction_norm"].map(rang_fonction)

# À rang égal, on garde la soumission la plus complète, puis la plus ancienne
district["nb_reponses"] = district.notna().sum(axis=1)
district = district.sort_values(["region", "district_norm", "rang", "nb_reponses", "_submission_time"],
                                ascending=[True, True, True, False, True])
doublons = district[district.duplicated(["region", "district_norm"], keep=False)]
print("Districts avec plusieurs répondants :", doublons["district_norm"].nunique())
print(doublons[["region", "district", "Function", "rang"]].to_string())

district = district.drop_duplicates(["region", "district_norm"], keep="first")
print("Districts retenus :", len(district))

# %% 7. Base restructurée : une ligne par structure
base = pd.concat([regional, district], ignore_index=True)
base["niveau"] = base["Health pyramid level"].map({"Regional": "Régional", "District": "District"})
print(pd.crosstab(base["region"], base["niveau"], margins=True))

# %% 8. Scores de préparation (définition NRD_Final : 6 piliers, 27 items)
# Codage : Oui = 1, Partiellement = 0,5, Non = 0 ; score du pilier = moyenne des items x 100
# Indices de colonnes dans l'export Kobo (bloc avant / bloc après)
PILIERS = {
    "P1_Coordination":   ([27, 30, 32, 34, 36, 38], [141, 144, 146, 148, 150, 152]),
    "P2_Surveillance":   ([55], [169]),
    "P3_EIR":            ([60, 63, 65, 67, 69], [174, 177, 179, 181, 183]),
    "P4_Points_entree":  ([71, 73, 75, 77, 79], [185, 188, 190, 192, 194]),
    "P5_Prise_en_charge": ([102, 107], [217, 222]),
    "P6_Logistique":     ([121, 123, 127, 129, 131, 133, 136, 138],
                          [236, 238, 242, 244, 246, 248, 251, 253]),
}
CODAGE = {"yes": 1.0, "partially": 0.5, "no": 0.0}

def recoder(serie):
    return serie.astype(str).str.strip().str.lower().map(CODAGE)

for periode, k in [("avant", 0), ("apres", 1)]:
    for pilier, colonnes in PILIERS.items():
        items = pd.concat([recoder(base.iloc[:, c]) for c in colonnes[k]], axis=1)
        base[f"{pilier}_{periode}"] = items.mean(axis=1) * 100
    cols = [f"{p}_{periode}" for p in PILIERS]
    # Score global = moyenne des piliers disponibles (le pilier EIR n'est renseigné que pour une partie)
    base[f"score_global_{periode}"] = base[cols].mean(axis=1)

def categorie(score):
    if pd.isna(score):
        return np.nan
    if score >= 80:
        return "Adéquat"
    if score >= 50:
        return "Modéré"
    return "Inadéquat"

for periode in ("avant", "apres"):
    base[f"cat_global_{periode}"] = base[f"score_global_{periode}"].map(categorie)

# %% 9. Résumé
for periode in ("avant", "apres"):
    s = base[f"score_global_{periode}"]
    print(f"Score global {periode} : {s.mean():.1f} ± {s.std():.1f} (n = {s.notna().sum()})")
    print(base[f"cat_global_{periode}"].value_counts().to_dict())

# %% 10. Export (fichier interne, non public : contient district et fonction)
colonnes_sorties = ["niveau", "region", "district", "Function"] + \
    [c for c in base.columns if c.startswith(("P1_", "P2_", "P3_", "P4_", "P5_", "P6_", "score_", "cat_"))]
base[colonnes_sorties].to_csv(DOSSIER / "donnees" / "nrd_restructuree_INTERNE.csv", index=False, encoding="utf-8-sig")
print("Export : donnees/nrd_restructuree_INTERNE.csv")
