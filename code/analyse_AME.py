# %% [markdown]
# # Déterminants de la non-pratique de l'allaitement maternel exclusif (AME)
#
# Étude cas-témoins menée dans quatre formations sanitaires de Sangmélima.
# Cas : mères n'ayant pas pratiqué l'AME. Témoins : mères l'ayant pratiqué.
#
# Ce script reprend la démarche du script d'origine (Analyse_AME.py) :
# tirage de 98 cas, appariement de 2 témoins par cas sur la FOSA, le sexe
# du nourrisson, l'âge de la mère et l'âge du nourrisson, puis analyse par
# blocs de déterminants (biologiques, environnementaux, comportementaux,
# organisationnels). Il corrige les points suivants :
#
# 1. Les codages des cas et des témoins sont harmonisés avant l'appariement
#    (espaces parasites, accords, « Oui » saisi à la place du chiffre 1).
# 2. Les témoins sont tirés sans remise : un témoin n'appartient qu'à une paire.
# 3. Le modèle est une vraie régression logistique conditionnelle
#    (statsmodels ConditionalLogit), et non une régression logistique
#    avec une indicatrice par strate.
# 4. Les variables sont choisies explicitement, bloc par bloc, et non par
#    mots-clés. Les variables numériques sont codées selon des seuils
#    justifiés, et non en quartiles.
# 5. Une analyse de sensibilité est faite sur les 428 participantes, sans
#    réappariement, par régression logistique ajustée sur la FOSA, le sexe
#    et l'âge du nourrisson.
#
# Les associations décrites ne doivent pas être lues comme des relations
# de causalité.

# %% Bibliothèques
import warnings
warnings.filterwarnings("ignore")

from pathlib import Path
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.discrete.conditional_models import ConditionalLogit

# %% Chemins (les données sont dans le sous-dossier "donnees")
DOSSIER = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
FICHIER_DONNEES = DOSSIER / "donnees" / "data_pamela.xlsx"
FICHIER_RESULTATS = DOSSIER / "resultats_AME.xlsx"

N_CAS = 98          # nombre de cas repris du script d'origine
N_TEMOINS = 2       # témoins par cas
GRAINE = 42         # graine du tirage, pour que le résultat soit reproductible

# %% Chargement
df = pd.read_excel(FICHIER_DONNEES)
print("Base brute :", df.shape[0], "lignes,", df.shape[1], "colonnes")

# %% Nettoyage des noms de colonnes
# On retire les espaces en début et en fin de nom, et on remplace les
# espaces internes par "_". Les accents sont conservés.
df.columns = (df.columns.str.strip()
                        .str.replace(r"\s+", "_", regex=True))

# %% Nettoyage des valeurs texte : espaces en début et en fin
# Exemple : "Masculin " chez les cas et "Masculin" chez les témoins.
for col in df.columns:
    if df[col].dtype == object or str(df[col].dtype) == "str":
        df[col] = df[col].apply(lambda v: v.strip() if isinstance(v, str) else v)

# %% Harmonisation des modalités saisies différemment chez les cas et les témoins
# Chaque ligne du dictionnaire ramène une variante à une modalité unique.
recodages = {
    "Groupe": {"Cas": "cas", "témoin": "témoin"},
    "Niveau_instruction_mère": {"Supérieure": "Supérieur", "Non Scolarisé": "Non scolarisé"},
    "Profession_mère": {"Elève/ étudiant": "Elève/étudiant", "fonctionnaire": "Fonctionnaire",
                        "secteur privé": "Secteur privé"},
    "Mode_accouchement": {"voie basse non instrumentale": "Voie basse non instrumentale",
                          "voie basse instrumentale": "Voie basse instrumentale"},
    "Séro_VIH": {"Inconnue": "Inconnu"},
    "Séro_Hep_B": {"Inconnue": "Inconnu"},
    "Séro_Hep_C": {"Inconnue": "Inconnu"},
    "Expérience_perso_AME": {"bonne": "Bonne", "mauvaise": "Mauvaise", "aucune": "Aucune"},
    # "Bonne" (2 témoins) ne correspond à aucune modalité attendue : valeur manquante
    "Adhésion_AME": {"pour": "Pour", "contre": "Contre", "Bonne": np.nan},
}
for col, correspondance in recodages.items():
    df[col] = df[col].replace(correspondance)

# %% Classe socio-économique : on ne garde que le numéro de classe
# Chez les cas, le chiffre 1 a été remplacé par "Oui" ("Classe Oui ...").
df["Classe_socio"] = (df["Classe_socio-économique_mère"]
                      .str.replace("Classe Oui", "Classe 1")
                      .str.extract(r"Classe (\d)")[0]
                      .astype(int))

# %% Heures de travail par jour : même erreur de saisie chez les cas
# "Oui" = 1, "Oui0" = 10, "Oui2" = 12, "Oui6" = 16, "Oui7" = 17
df["Heures_travail"] = pd.to_numeric(
    df["Nbre_Heure_travail_jour"].astype(str).str.replace("Oui", "1"), errors="coerce")

# %% Valeurs "0" dans des variables Oui/Non : valeurs manquantes
# (1 ou 2 témoins par variable)
for col in ["Anomalie_sécrétion_mammaires_post_partum", "Crevasses_post_partum",
            "Engorgement_mammaires_post_partum", "Douleur_périnée", "dorsalgie_post_partum"]:
    df[col] = df[col].where(df[col].isin(["Oui", "Non"]))

# %% Âge de la mère aberrant (1 an) : valeur manquante
print("Âges de la mère < 13 ans :", (df["âge_mère_en_année"] < 13).sum())
df.loc[df["âge_mère_en_année"] < 13, "âge_mère_en_année"] = np.nan

# %% Variable réponse : 1 = cas (non-pratique de l'AME), 0 = témoin
df["event"] = (df["Groupe"] == "cas").astype(int)
print(df["Groupe"].value_counts())

# %% Contrôle : les variables d'appariement ont maintenant les mêmes modalités
print(pd.crosstab(df["FOSA"], df["Groupe"]))
print(pd.crosstab(df["sexe_nourrisson"], df["Groupe"]))

# %% [markdown]
# ## Construction des variables explicatives
# Toutes les variables sont codées 1 = exposée, 0 = non exposée, ou en
# catégories avec une modalité de référence explicite.

# %% Fonction utilitaire : Oui -> 1, Non -> 0
def oui_non(serie):
    return serie.map({"Oui": 1, "Non": 0})

# %% Bloc biologique
df["lait_insuffisant"] = (df["Production_Lait_Maternel"] == "Insuffisante").astype(int)
df["cesarienne"] = (df["Mode_accouchement"] == "Césarienne").astype(int)
df["jumeaux"] = (df["Nombre_nourrisson"] == "Jumeaux").astype(int)
df["premature"] = (df["Accouchement_à_terme"] == "Non").astype(int)
df["anxiete_pp"] = oui_non(df["anxiété_post_partum"])
df["patho_mammaire_pp"] = (df["Aucune_Pathologie_mammaires_post_partum"] == "Non").astype(int)
df["crevasses_pp"] = oui_non(df["Crevasses_post_partum"])
df["douleur_mamelon_pp"] = oui_non(df["Douleur_mamelonnaire_post_partum"])
df["dorsalgie_pp"] = oui_non(df["dorsalgie_post_partum"])
df["douleur_perinee_pp"] = oui_non(df["Douleur_périnée"])
df["paludisme_pp"] = oui_non(df["Paludisme_post_partum"])
df["refus_sein"] = oui_non(df["Refus_sein"])
df["inn"] = oui_non(df["INN"])
# Sérologies : référence = Négatif
df["vih"] = pd.Categorical(df["Séro_VIH"], categories=["Négatif", "Positif", "Inconnu"])
df["hep_b"] = pd.Categorical(df["Séro_Hep_B"], categories=["Négatif", "Positif", "Inconnu"])
# Hépatite C : aucune femme positive, seule la comparaison Inconnu/Négatif existe
df["hep_c_inconnue"] = (df["Séro_Hep_C"] == "Inconnu").astype(int)

# %% Bloc environnemental (socio-démographique et informationnel)
df["instruction"] = df["Niveau_instruction_mère"].replace(
    {"Non scolarisé": "Primaire ou moins", "Primaire": "Primaire ou moins"})
df["instruction"] = pd.Categorical(df["instruction"],
                                   categories=["Supérieur", "Secondaire", "Primaire ou moins"])
df["sans_conjoint"] = (df["Statut_matrimonial_mère"] != "Mariée").astype(int)
df["profession"] = pd.Categorical(df["Profession_mère"],
                                  categories=["Sans emploi", "Elève/étudiant", "Commerçant",
                                              "Secteur privé", "Fonctionnaire"])
# Classe 3 : 4 femmes seulement, regroupée avec la classe 2
df["revenu_bas"] = (df["Classe_socio"] == 1).astype(int)
df["sans_conge_maternite"] = (df["Congés_maternité"] == "Non").astype(int)
df["info_cpn"] = oui_non(df["CPN_Source_information_AME"])
df["info_vaccination"] = oui_non(df["Service_vaccination_Source_information_AME"])
df["info_media"] = oui_non(df["Média_Source_information_AME"])
df["info_entourage"] = oui_non(df["Entourage_Source_information_AME"])
df["info_reseaux_sociaux"] = oui_non(df["Réseaux_sociaux_Source_information_AME"])
df["expose_pub_lait_artificiel"] = oui_non(df["Pub_LA"])
# Plus de 8 heures de travail par jour (au-delà d'une journée de travail standard)
df["travail_plus_8h"] = (df["Heures_travail"] > 8).astype(float)
df.loc[df["Heures_travail"].isna(), "travail_plus_8h"] = np.nan

# %% Bloc comportemental
df["experience_ame"] = pd.Categorical(df["Expérience_perso_AME"],
                                      categories=["Bonne", "Mauvaise", "Aucune"])
df["contre_ame"] = df["Adhésion_AME"].map({"Contre": 1, "Pour": 0})
df["nourrice"] = oui_non(df["Nourrice"])
# Mise au sein au-delà d'une heure (recommandation OMS : dans l'heure qui suit la naissance)
df["mise_au_sein_tardive"] = (df["Délai_de_mise_au_sein_après_la_naissance_en_heure"] > 1).astype(int)
df["primipare"] = (df["Rang_fratrie"] == 1).astype(int)

# %% Bloc organisationnel
df["grossesse_mal_suivie"] = (df["Grossesse_bien_suivie"] == "Non").astype(int)
df["sans_suivi_post_partum"] = (df["Suivi_post_Partum"] == "Non").astype(int)
df["sans_conseil_ame_pp"] = (df["conseils_post_partum_AME"] == "Non").astype(int)
df["sans_autorisation_tetees"] = (df["Autorisation_heures_tétées"] == "Non").astype(int)
df["accouchement_hors_hopital"] = (df["Lieu_accouchement"] != "Hôpital").astype(int)
df["choix_proximite"] = oui_non(df["Proximité_avec_le_domicile"])
df["choix_convenance"] = oui_non(df["Convenance"])
df["choix_moyens_financiers"] = oui_non(df["Moyens_financiers"])
df["choix_reference_medicale"] = oui_non(df["Référence_médicale_Motif_choix_lieu_accouchement"])

# %% Liste des variables par bloc
blocs = {
    "Biologique": ["lait_insuffisant", "cesarienne", "jumeaux", "premature", "anxiete_pp",
                   "patho_mammaire_pp", "crevasses_pp", "douleur_mamelon_pp", "dorsalgie_pp",
                   "douleur_perinee_pp", "paludisme_pp", "refus_sein", "inn", "vih", "hep_b",
                   "hep_c_inconnue"],
    "Environnemental": ["instruction", "sans_conjoint", "profession", "revenu_bas",
                        "sans_conge_maternite", "info_cpn", "info_vaccination", "info_media",
                        "info_entourage", "info_reseaux_sociaux", "expose_pub_lait_artificiel",
                        "travail_plus_8h"],
    "Comportemental": ["experience_ame", "contre_ame", "nourrice", "mise_au_sein_tardive",
                       "primipare"],
    "Organisationnel": ["grossesse_mal_suivie", "sans_suivi_post_partum", "sans_conseil_ame_pp",
                        "sans_autorisation_tetees", "accouchement_hors_hopital", "choix_proximite",
                        "choix_convenance", "choix_moyens_financiers", "choix_reference_medicale"],
}

# Variables écartées et raison (reportées dans le fichier de résultats)
variables_ecartees = pd.DataFrame([
    ("Motif", "Raison déclarée du choix d'allaitement : elle décrit la réponse elle-même "
              "(raisonnement circulaire). C'est l'origine de « décision du conjoint »."),
    ("Connaissance_sur_AME", "Modalités différentes chez les cas (Bonne/Mauvaise) et les témoins "
                             "(Bon/Moyen/Insuffisant/Mauvais) : non comparable."),
    ("Méthode_utilisée_pour_AM", "Modalité « Aucune » présente chez les cas seulement : décrit la réponse."),
    ("Malformation_congénitale", "2 cas, 0 témoin : effectif trop faible."),
    ("Âge de la mère, âge et sexe du nourrisson, FOSA", "Variables d'appariement."),
], columns=["Variable", "Raison"])

# %% [markdown]
# ## Appariement 1:2 sans remise

# %% Tirage des 98 cas
rng = np.random.default_rng(GRAINE)
cas_tous = df[df["event"] == 1]
temoins_tous = df[df["event"] == 0]
cas_tires = cas_tous.sample(n=N_CAS, random_state=GRAINE)

# %% Niveaux de relâchement des critères (repris du script d'origine)
niveaux = [
    {"tol_mere": 0, "tol_nour": 0, "fosa_libre": False, "sexe_libre": False},
    {"tol_mere": 1, "tol_nour": 0, "fosa_libre": False, "sexe_libre": False},
    {"tol_mere": 1, "tol_nour": 1, "fosa_libre": False, "sexe_libre": False},
    {"tol_mere": 2, "tol_nour": 1, "fosa_libre": False, "sexe_libre": False},
    {"tol_mere": 1, "tol_nour": 1, "fosa_libre": True, "sexe_libre": False},
    {"tol_mere": 2, "tol_nour": 2, "fosa_libre": True, "sexe_libre": False},
    {"tol_mere": 2, "tol_nour": 2, "fosa_libre": True, "sexe_libre": True},
]

# %% Boucle d'appariement : chaque témoin retenu est retiré du réservoir
disponibles = temoins_tous.copy()
lignes = []
journal = []

for num_paire, (_, cas) in enumerate(cas_tires.iterrows(), start=1):
    choisis = None
    niveau_utilise = 8   # 8 = dernier recours, aucun critère respecté
    for k, niv in enumerate(niveaux, start=1):
        filtre = pd.Series(True, index=disponibles.index)
        if not niv["fosa_libre"]:
            filtre &= disponibles["FOSA"] == cas["FOSA"]
        if not niv["sexe_libre"]:
            filtre &= disponibles["sexe_nourrisson"] == cas["sexe_nourrisson"]
        if pd.notna(cas["âge_mère_en_année"]):
            filtre &= (disponibles["âge_mère_en_année"] - cas["âge_mère_en_année"]).abs() <= niv["tol_mere"]
        filtre &= (disponibles["âge_nourrisson_en_mois"] - cas["âge_nourrisson_en_mois"]).abs() <= niv["tol_nour"]
        reservoir = disponibles[filtre]
        if len(reservoir) >= N_TEMOINS:
            choisis = reservoir.sample(n=N_TEMOINS, random_state=rng.integers(1_000_000))
            niveau_utilise = k
            break
    if choisis is None:
        # Dernier recours : témoins restants les plus proches en âge du nourrisson
        ecart = (disponibles["âge_nourrisson_en_mois"] - cas["âge_nourrisson_en_mois"]).abs()
        choisis = disponibles.loc[ecart.sort_values().index[:N_TEMOINS]]
    disponibles = disponibles.drop(choisis.index)

    lignes.append(cas.to_frame().T.assign(paire=num_paire))
    lignes.append(choisis.assign(paire=num_paire))
    journal.append({"paire": num_paire, "ID_cas": cas["ID"], "niveau": niveau_utilise,
                    "meme_FOSA": (choisis["FOSA"] == cas["FOSA"]).all(),
                    "meme_sexe": (choisis["sexe_nourrisson"] == cas["sexe_nourrisson"]).all()})

apparie = pd.concat(lignes, ignore_index=True)
journal = pd.DataFrame(journal)

# Les colonnes ont pu passer en type "object" lors de la concaténation
for col in apparie.columns:
    if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
        apparie[col] = pd.to_numeric(apparie[col])
for col in ["vih", "hep_b", "instruction", "profession", "experience_ame"]:
    apparie[col] = pd.Categorical(apparie[col], categories=df[col].cat.categories)

print("Échantillon apparié :", apparie.shape[0], "lignes,",
      apparie.loc[apparie.event == 0, "ID"].nunique(), "témoins distincts")

# %% Qualité de l'appariement
print(journal["niveau"].value_counts().sort_index())
print("Paires de même FOSA :", journal["meme_FOSA"].mean().round(3))
print("Paires de même sexe :", journal["meme_sexe"].mean().round(3))

# %% [markdown]
# ## Régression logistique conditionnelle

# %% Fonctions utilitaires pour estimer et mettre en forme les OR
def matrice(donnees, variables):
    """Construit la matrice des variables explicatives (indicatrices pour les catégories)."""
    X = pd.get_dummies(donnees[variables], drop_first=True, dtype=float)
    return X


def table_or(resultat, bloc, modele):
    params = resultat.params
    ic = resultat.conf_int()
    return pd.DataFrame({
        "Bloc": bloc, "Modèle": modele, "Terme": params.index,
        "OR": np.exp(params.values),
        "IC95_inf": np.exp(ic[0].values), "IC95_sup": np.exp(ic[1].values),
        "p": resultat.pvalues.values,
    })


def clogit(donnees, variables):
    d = donnees[["event", "paire"] + variables].dropna()
    X = matrice(d, variables)
    X = X.loc[:, X.std() > 0]   # retire une modalité absente de l'échantillon
    modele = ConditionalLogit(d["event"].astype(int), X, groups=d["paire"])
    return modele.fit(disp=False), len(d)

# %% Effectifs descriptifs : n exposés chez les cas et chez les témoins
def effectifs(donnees, variable):
    X = matrice(donnees, [variable])
    sortie = []
    for terme in X.columns:
        expose = X[terme] == 1
        sortie.append({"Terme": terme,
                       "Cas_exposés": int((expose & (donnees["event"] == 1)).sum()),
                       "Témoins_exposés": int((expose & (donnees["event"] == 0)).sum())})
    return pd.DataFrame(sortie)

# %% Analyse univariée, bloc par bloc
univ = []
for bloc, variables in blocs.items():
    for v in variables:
        try:
            res, n = clogit(apparie, [v])
            t = table_or(res, bloc, "Univarié").merge(effectifs(apparie, v), on="Terme", how="left")
            t["N"] = n
            t["Variable"] = v
            univ.append(t)
        except Exception as e:
            print("Échec univarié pour", v, ":", e)
univ = pd.concat(univ, ignore_index=True)

# Effectif exposé trop faible : estimation instable, signalée
univ["Avertissement"] = np.where((univ["Cas_exposés"] + univ["Témoins_exposés"]) < 10,
                                 "moins de 10 exposées : estimation instable", "")
print(univ.round(3).to_string())

# %% Analyse multivariée par bloc
# Variables retenues : p < 0,20 en univarié et au moins 10 femmes exposées.
retenues = (univ[(univ["p"] < 0.20) & (univ["Avertissement"] == "")]
            .groupby("Bloc")["Variable"].unique())

multi = []
for bloc, variables in retenues.items():
    variables = list(variables)
    res, n = clogit(apparie, variables)
    t = table_or(res, bloc, "Multivarié (bloc)")
    t["N"] = n
    multi.append(t)
    print(bloc, ": n =", n)
    print(t.round(3).to_string())
multi = pd.concat(multi, ignore_index=True)

# %% Modèle final : variables significatives (p < 0,05) dans leur bloc
termes_sig = multi.loc[multi["p"] < 0.05, "Terme"]
variables_finales = sorted({v for v in univ["Variable"].unique()
                            if any(t == v or t.startswith(v + "_") for t in termes_sig)})
res_final, n_final = clogit(apparie, variables_finales)
final = table_or(res_final, "Tous blocs", "Modèle final")
final["N"] = n_final
print("Modèle final : n =", n_final)
print(final.round(3).to_string())

# %% [markdown]
# ## Analyse de sensibilité sur les 428 participantes
# Le recrutement est déjà équilibré par FOSA. On estime donc les mêmes
# associations sur toute la base, par régression logistique ajustée sur
# la FOSA, le sexe et l'âge du nourrisson, sans réappariement.

# %% Modèle de sensibilité (variables du modèle final)
df["fosa"] = df["FOSA"].astype("category")
df["masculin"] = (df["sexe_nourrisson"] == "Masculin").astype(int)
d = df[["event", "fosa", "masculin", "âge_nourrisson_en_mois"] + variables_finales].dropna()
d = d.rename(columns={"âge_nourrisson_en_mois": "age_nourrisson"})
X = matrice(d, variables_finales)
formule_vars = " + ".join(f"Q('{c}')" for c in X.columns)
d = pd.concat([d[["event", "fosa", "masculin", "age_nourrisson"]], X], axis=1)
res_sens = smf.logit(f"event ~ {formule_vars} + C(fosa) + masculin + age_nourrisson",
                     data=d).fit(disp=False)
sens = table_or(res_sens, "Tous blocs", "Sensibilité (n = 428, logistique ajustée)")
sens["Terme"] = sens["Terme"].str.replace(r"Q\('(.+)'\)", r"\1", regex=True)
sens["N"] = len(d)
sens = sens[~sens["Terme"].isin(["Intercept"]) & ~sens["Terme"].str.startswith("C(fosa)")]
print(sens.round(3).to_string())

# %% Comparaison apparié / base complète
comparaison = final[["Terme", "OR", "IC95_inf", "IC95_sup", "p"]].merge(
    sens[["Terme", "OR", "IC95_inf", "IC95_sup", "p"]], on="Terme",
    suffixes=("_apparie", "_base_complete"))
print(comparaison.round(3).to_string())

# %% Export des résultats
# L'échantillon apparié est exporté sans l'adresse (donnée identifiante).
with pd.ExcelWriter(FICHIER_RESULTATS) as w:
    univ.to_excel(w, sheet_name="Univarie", index=False)
    multi.to_excel(w, sheet_name="Multivarie_par_bloc", index=False)
    final.to_excel(w, sheet_name="Modele_final", index=False)
    comparaison.to_excel(w, sheet_name="Sensibilite_base_complete", index=False)
    journal.to_excel(w, sheet_name="Qualite_appariement", index=False)
    variables_ecartees.to_excel(w, sheet_name="Variables_ecartees", index=False)
    apparie.drop(columns=["Adresse"]).to_excel(w, sheet_name="Echantillon_apparie", index=False)
print("Résultats écrits dans", FICHIER_RESULTATS)
