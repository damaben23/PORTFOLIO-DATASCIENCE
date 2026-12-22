# %% [markdown]
# # Reproduction en Python des analyses du mémoire
# **Hypertension artérielle, indices d'adiposité et apport en métaux lourds (Kaélé)**
#
# Analyses réalisées à l'origine sous SPSS 25, reprises ici à partir du seul
# fichier Excel `data Ben trier.xlsx`. Les codes des variables sont traduits en
# libellés à l'aide de dictionnaires écrits dans le code, repris du dictionnaire
# de la base SPSS.
#
# Le fichier Excel doit se trouver dans le même dossier que ce notebook (ou script).
#
# Prérequis (à installer une seule fois) :
# `pip install pandas openpyxl scipy statsmodels matplotlib seaborn`

# %% 0. BIBLIOTHÈQUES ET CHEMINS
# pandas : manipulation des tableaux de données
# scipy.stats : tests statistiques classiques (khi-deux, Mann-Whitney, etc.)
# statsmodels : régressions et tests de normalité
# matplotlib et seaborn : graphiques

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
import statsmodels.formula.api as smf
from statsmodels.stats.anova import anova_lm
from statsmodels.stats.diagnostic import lilliefors
from statsmodels.stats.outliers_influence import variance_inflation_factor

FICHIER_XLSX = Path("data Ben trier.xlsx")

# Dossier où seront enregistrées les figures
DOSSIER_FIGURES = Path("figures")
DOSSIER_FIGURES.mkdir(exist_ok=True)

# Affichage plus lisible des tableaux
pd.set_option("display.max_columns", 60)
pd.set_option("display.width", 120)
pd.set_option("display.float_format", "{:.3f}".format)
sns.set_theme(style="whitegrid")


# %% 1. CHARGEMENT DES DONNÉES
# Le classeur contient deux feuilles : les données des participants
# (première feuille) et les concentrations en métaux ("Métaux").

classeur = pd.ExcelFile(FICHIER_XLSX)
print("Feuilles du classeur :", classeur.sheet_names)

brut = pd.read_excel(classeur, sheet_name=0)
print("Dimensions de la base brute :", brut.shape)  # (lignes, colonnes)
brut.head()


# %% [markdown]
# ## 2. Nettoyage et préparation
# La base brute compte 99 participants, la base analysée dans le mémoire 82.
# Les étapes ci-dessous documentent chaque correction.

# %% 2.1 Noms de colonnes
# Certains noms se terminent par un espace ("Restaurant ", "Sous_antihypertenseur ")
# ou contiennent des accents : on les nettoie pour pouvoir les écrire facilement.
df = brut.copy()
df.columns = df.columns.str.strip()

df = df.rename(columns={
    "âge": "age_ans",
    "réligion": "religion",
    "scolarité": "scolarite",
    "Revenu_mensuel_du_ménage": "revenu",
    "sta_matrimo": "statut_matrimonial",
    "Mode_de_déplacement": "deplacement",
    "conseil_diététique": "conseil_dietetique",
    "Activité_sporive": "activite_sportive",
    "Antécédents_familiaux": "antecedents_familiaux",
    "Sous_antihypertenseur": "sous_antihypertenseur",
    "Statut_hypertensive": "hta_mesuree",
})
print(df.columns.tolist())

# %% 2.2 Colonnes en double
# Le sexe apparaît trois fois (sex, sexe, sex.1) et l'âge deux fois (âge, age).
# On vérifie qu'elles sont identiques avant de n'en garder qu'une.
print("sex = sexe :", df["sex"].equals(df["sexe"]))
print("sex = sex.1 :", df["sex"].equals(df["sex.1"]))
print("âge = age :", df["age_ans"].equals(df["age"]))
df = df.drop(columns=["sexe", "sex.1", "age"])

# Lignes en double (même code participant)
print("Codes en double :", df["code"].duplicated().sum())

# %% 2.3 Sélection des 82 participants de la base finale
# Le mémoire porte sur 82 participants. Critère indiqué : suppression des
# lignes sans données importantes. Une règle automatique (exclure les lignes
# avec des valeurs manquantes) ne retrouve pas les 82 participants :
#   - codes 77 et 90 : 9 valeurs manquantes (pression artérielle non mesurée),
#     ils sont bien exclus par cette règle ;
#   - les 15 autres codes exclus n'ont aucune valeur manquante dans l'Excel ;
#   - le code 89, conservé dans la base finale, a 9 valeurs manquantes
#     (sa pression artérielle a été complétée dans SPSS).
# On garde donc la liste des codes exclus, repérée en comparant l'Excel et la
# base finale.
codes_exclus = [16, 34, 35, 41, 42, 59, 61, 67, 75, 77, 90, 92, 93, 94, 97, 98, 100]

print(df.loc[df["code"].isin(codes_exclus), ["code", "age_ans", "sex", "IMC", "PAS", "PAD"]])

df = df[~df["code"].isin(codes_exclus)].reset_index(drop=True)
print("Participants retenus :", len(df))

# %% 2.4 Valeurs manquantes
manquants = df.isna().sum()
print(manquants[manquants > 0])
print(df.loc[df.isna().any(axis=1), ["code", "PAS", "PAD", "fumeurs", "fce_sport", "hta_mesuree"]])
# Le code 89 n'a pas de pression artérielle dans l'Excel : il sera exclu
# automatiquement des analyses portant sur la PAS, la PAD et l'HTA (n = 81).

# %% 2.5 Codes hors dictionnaire
# Certaines valeurs ne correspondent à aucune modalité du dictionnaire SPSS.
# On les signale, puis on les met en valeur manquante pour ne pas fausser
# les pourcentages.
codes_valides = {
    "scolarite": [1, 2, 3, 4],
    "profession": [1, 2, 3, 4, 5, 6, 7],
    "Ethnie": [6, 17, 20, 22, 25, 26, 27],
    "deplacement": [1, 2, 3, 4],
    "Source_eau": [1, 2, 3, 4],
}
for var, valides in codes_valides.items():
    hors_dico = df.loc[~df[var].isin(valides), ["code", var]]
    if len(hors_dico) > 0:
        print(f"\n{var} : {len(hors_dico)} valeur(s) hors dictionnaire")
        print(hors_dico[var].value_counts())
        df.loc[~df[var].isin(valides), var] = np.nan

# %% 2.6 Contrôles de cohérence des mesures anthropométriques
# On recalcule les indices à partir des mesures brutes. Ces contrôles ne
# modifient pas la base : les analyses utilisent les indices saisis.

# a) La colonne Taille_m a été déduite du poids avec un IMC fixé à 25
print("Taille_m = racine(poids / 25) pour tous :",
      np.allclose(df["Taille_m"], np.sqrt(df["Poids"] / 25), atol=0.001))

# b) L'IAC de l'Excel a été calculé avec cette taille déduite, et non avec Taille_cm
iac_avec_taille_m = df["Tour_hanche"] / df["Taille_m"] ** 1.5 - 18
print("IAC = tour de hanche / Taille_m^1,5 - 18 pour tous :",
      np.allclose(df["IAC"], iac_avec_taille_m))

# c) IMC saisi comparé à l'IMC recalculé avec Taille_cm
imc_recalcule = df["Poids"] / (df["Taille_cm"] / 100) ** 2
print("IMC saisi différent de l'IMC recalculé (écart > 1) :",
      ((imc_recalcule - df["IMC"]).abs() > 1).sum(), "participants")

# d) Tailles invraisemblables
print("Tailles > 200 cm :", (df["Taille_cm"] > 200).sum(), "participants")

# e) RTH = tour de taille / tour de hanche
rth_recalcule = df["Tour_taille"] / df["Tour_hanche"]
print("RTH différent du rapport recalculé (écart > 0,01) :",
      ((rth_recalcule - df["RTH"]).abs() > 0.01).sum(), "participants")

# %% 2.7 Variables dérivées

# Tranches d'âge (comme AGE_EN_CATEGORIE dans SPSS)
df["age_categorie"] = pd.cut(df["age_ans"], bins=[0, 19, 39, 59, 120],
                             labels=[1, 2, 3, 4]).astype(int)

# Statut pondéral selon l'IMC (normes OMS) : la variable "statut_ponderal" de
# l'Excel a une valeur manquante et 2 erreurs de classement, on la recalcule.
df["statut_IMC"] = np.where(df["IMC"] >= 30, "Obèse", "Surpoids")
print(pd.crosstab(df["statut_ponderal"], df["statut_IMC"], dropna=False))

df["classe_IMC"] = pd.cut(
    df["IMC"],
    bins=[25, 30, 35, 40, 100],
    right=False,
    labels=["Surpoids (25-29,9)", "Obésité modérée (30-34,9)",
            "Obésité sévère (35-39,9)", "Obésité morbide (>= 40)"],
)

# Statut pondéral selon l'IAC (seuils du mémoire) :
# obésité si IAC > 25 % chez l'homme, IAC > 38 % chez la femme
obese_iac = ((df["sex"] == 1) & (df["IAC"] > 25)) | ((df["sex"] == 2) & (df["IAC"] > 38))
df["statut_ponderal_IAC"] = np.where(obese_iac, 2, 1)

# HTA codée en 0/1 pour les modèles (dans l'Excel : 1 = Oui, 2 = Non)
df["HTA"] = df["hta_mesuree"].map({1: 1, 2: 0})

# %% 2.8 Libellés des modalités (dictionnaire repris de la base SPSS)
libelles = {
    "sex": {1: "Homme", 2: "Femme"},
    "age_categorie": {1: "< 20 ans", 2: "20 - 39 ans", 3: "40 - 59 ans", 4: ">= 60 ans"},
    "statut_matrimonial": {1: "Célibataire", 2: "Marié", 3: "Divorcé", 4: "Veuf(ve)"},
    "religion": {1: "Chrétien", 2: "Musulman", 3: "Animiste", 4: "Libre penseur"},
    "scolarite": {1: "Pas d'éducation formelle", 2: "Primaire", 3: "Secondaire", 4: "Supérieur"},
    "profession": {1: "Fonctionnaire", 2: "Retraité", 3: "Commerçant", 4: "Ménagère",
                   5: "Agriculteur", 6: "Sans emploi", 7: "Autre"},
    "Ethnie": {6: "Bamiléké", 17: "Kirdi", 20: "Massa", 22: "Moundang", 25: "Peuls",
               26: "Tikar", 27: "Toupouri"},
    "revenu": {1: "< 50 000 Fcfa", 2: "50 000 - 150 000 Fcfa", 3: "> 150 000 Fcfa"},
    "mur_maison": {1: "Terre crue", 2: "Terre cuite", 3: "Bois", 4: "Bloc de ciment"},
    "Stade_HTA": {1: "Optimale", 2: "Normale", 3: "Préhypertension",
                  4: "HTA grade I", 5: "HTA grade II", 6: "HTA grade III"},
    "Source_alimentaire": {1: "Marché local", 2: "Supermarché", 3: "Producteur local"},
    "Source_eau": {1: "Robinet", 2: "Puits", 3: "Rivière", 4: "Eau minérale"},
    "deplacement": {1: "Marche à pieds", 2: "Vélo", 3: "Moto", 4: "Voiture"},
    "statut_ponderal_IAC": {1: "Surpoids", 2: "Obèse"},
}
oui_non = {1: "Oui", 2: "Non"}
for col in ["Conservation_alimentaire", "Restaurant", "Alimentation_rapide",
            "conseil_dietetique", "Alcool", "fumeurs", "activite_sportive",
            "antecedents_familiaux", "sous_antihypertenseur", "hta_mesuree",
            "obesi_abdoTT", "obesi_abdo_RTH"]:
    libelles[col] = oui_non

# Copie "lisible" de la base, avec les libellés à la place des codes
df_lib = df.copy()
for col, dico in libelles.items():
    df_lib[col] = df[col].map(dico)

df_lib[["code", "sex", "age_ans", "IMC", "statut_IMC", "PAS", "PAD", "hta_mesuree"]].head()


# %% 3. CARACTÉRISTIQUES SOCIODÉMOGRAPHIQUES (Tableau IV)
# Pour chaque variable : effectif (n) et pourcentage (%)

variables_socio = ["sex", "age_categorie", "statut_matrimonial", "religion",
                   "scolarite", "profession", "Ethnie", "revenu", "mur_maison"]

for var in variables_socio:
    effectifs = df_lib[var].value_counts()
    pourcentages = df_lib[var].value_counts(normalize=True) * 100
    tableau = pd.DataFrame({"n": effectifs, "%": pourcentages.round(1)})
    print(f"\n--- {var} ---")
    print(tableau)

# Âge : statistiques descriptives
print("\nÂge (années) :")
print("  Médiane :", df["age_ans"].median())
print("  Moyenne ± écart-type :", round(df["age_ans"].mean(), 2), "±", round(df["age_ans"].std(), 2))
print("  Min - Max :", df["age_ans"].min(), "-", df["age_ans"].max())

# Figure : répartition selon le sexe
plt.figure(figsize=(5, 5))
df_lib["sex"].value_counts().plot.pie(autopct="%1.1f%%", startangle=90)
plt.ylabel("")
plt.title("Répartition de la population selon le sexe")
plt.savefig(DOSSIER_FIGURES / "fig_sexe.png", dpi=150, bbox_inches="tight")
plt.show()


# %% 4. PARAMÈTRES CLINIQUES : PRESSION ARTÉRIELLE ET HTA (Figure 5)

# 4.1 Répartition selon le stade de la pression artérielle
ordre_stades = ["Optimale", "Normale", "Préhypertension",
                "HTA grade I", "HTA grade II", "HTA grade III"]
stades = df_lib["Stade_HTA"].value_counts().reindex(ordre_stades)
stades_pct = (stades / stades.sum() * 100).round(2)
print(pd.DataFrame({"n": stades, "%": stades_pct}))

plt.figure(figsize=(8, 4))
sns.barplot(x=stades_pct.index, y=stades_pct.values, color="steelblue")
plt.ylabel("Pourcentage (%)")
plt.xlabel("")
plt.title("Répartition de la population selon le grade de la pression artérielle")
plt.xticks(rotation=20)
plt.savefig(DOSSIER_FIGURES / "fig5_stade_HTA.png", dpi=150, bbox_inches="tight")
plt.show()

# 4.2 PAS et PAD : médiane (Q1 ; Q3) et IC à 95 % de la moyenne
# Remarque : SPSS calcule les quartiles avec la méthode "moyenne pondérée"
# qui correspond à method="weibull" dans numpy. On l'utilise pour retrouver
# les mêmes valeurs que SPSS.
for var in ["PAS", "PAD"]:
    x = df[var].dropna()
    q1, mediane, q3 = np.quantile(x, [0.25, 0.50, 0.75], method="weibull")
    moyenne = x.mean()
    ic_bas, ic_haut = stats.t.interval(0.95, df=len(x) - 1, loc=moyenne, scale=stats.sem(x))
    print(f"{var} : médiane = {mediane} ({q1:.2f} ; {q3:.2f}) mmHg, "
          f"IC 95 % de la moyenne = [{ic_bas:.2f} ; {ic_haut:.2f}]")

# 4.3 Prévalence de l'HTA mesurée
# L'HTA déclarée (34,15 % dans le mémoire) n'existe pas dans le fichier Excel :
# elle a été ajoutée dans la base SPSS et ne peut pas être reproduite ici.
print("HTA mesurée (%) :")
print((df_lib["hta_mesuree"].value_counts(normalize=True) * 100).round(2))

plt.figure(figsize=(5, 5))
df_lib["hta_mesuree"].value_counts().plot.pie(autopct="%1.2f%%", startangle=90)
plt.title("HTA mesurée")
plt.ylabel("")
plt.savefig(DOSSIER_FIGURES / "fig_HTA_mesuree.png", dpi=150, bbox_inches="tight")
plt.show()

# 4.4 Statut pondéral selon l'IMC (Figure 8) et selon l'IAC
print("\nClasses d'IMC (%) :")
print((df["classe_IMC"].value_counts(normalize=True, sort=False) * 100).round(2))
print("\nStatut pondéral selon l'IMC (%) :")
print((df["statut_IMC"].value_counts(normalize=True) * 100).round(2))
print("\nStatut pondéral selon l'IAC (%) :")
print((df_lib["statut_ponderal_IAC"].value_counts(normalize=True) * 100).round(2))

plt.figure(figsize=(7, 4))
sns.countplot(x=df["classe_IMC"], color="darkorange")
plt.xlabel("")
plt.ylabel("Effectif")
plt.title("Répartition de la population selon le statut pondéral (IMC)")
plt.xticks(rotation=15)
plt.savefig(DOSSIER_FIGURES / "fig8_statut_ponderal_IMC.png", dpi=150, bbox_inches="tight")
plt.show()


# %% 5. HTA SELON LE SEXE : KHI-DEUX ET ODDS RATIO (Tableau V)

# 5.1 Tableau croisé avec effectifs et pourcentages en ligne
tableau_sexe = pd.crosstab(df_lib["sex"], df_lib["hta_mesuree"], margins=True, margins_name="Total")
tableau_sexe = tableau_sexe[["Oui", "Non", "Total"]]
print(tableau_sexe)
print((pd.crosstab(df_lib["sex"], df_lib["hta_mesuree"], normalize="index") * 100).round(1))

# 5.2 Test du khi-deux
# Pour un tableau 2x2, SPSS affiche la correction de continuité de Yates
# et le test exact de Fisher. On calcule les trois versions.
table_2x2 = pd.crosstab(df_lib["sex"], df_lib["hta_mesuree"])[["Oui", "Non"]]
chi2, p_pearson, ddl, attendus = stats.chi2_contingency(table_2x2, correction=False)
chi2_yates, p_yates, _, _ = stats.chi2_contingency(table_2x2, correction=True)
_, p_fisher = stats.fisher_exact(table_2x2)

print(f"\nKhi-deux de Pearson = {chi2:.3f}, ddl = {ddl}, p = {p_pearson:.3f}")
print(f"Khi-deux avec correction de Yates : p = {p_yates:.3f}")
print(f"Test exact de Fisher : p = {p_fisher:.3f}")
print("Effectifs théoriques (tous doivent être >= 5) :")
print(attendus.round(2))

# 5.3 Odds ratio et IC à 95 % (méthode de Woolf, comme SPSS)
# SPSS calcule l'OR à partir de la première ligne du tableau (Homme, code 1)
# rapportée à la deuxième (Femme, code 2). On fait de même ici.
a = table_2x2.loc["Homme", "Oui"]
b = table_2x2.loc["Homme", "Non"]
c = table_2x2.loc["Femme", "Oui"]
d = table_2x2.loc["Femme", "Non"]

odds_ratio = (a * d) / (b * c)
erreur_log_or = np.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
ic_or_bas = np.exp(np.log(odds_ratio) - 1.96 * erreur_log_or)
ic_or_haut = np.exp(np.log(odds_ratio) + 1.96 * erreur_log_or)
print(f"\nOR (hommes vs femmes) = {odds_ratio:.3f} ; IC 95 % [{ic_or_bas:.3f} ; {ic_or_haut:.3f}]")


# %% 6. PARAMÈTRES ANTHROPOMÉTRIQUES ET NORMALITÉ (Tableau VI)
# Pour chaque indice : médiane (Q1 ; Q3), moyenne ± écart-type, min-max,
# IC 95 % de la moyenne et test de normalité de Kolmogorov-Smirnov.
# SPSS applique la correction de Lilliefors au test de Kolmogorov-Smirnov :
# on utilise donc la fonction lilliefors() de statsmodels, avec
# pvalmethod="approx" (approximation de Dallal-Wilkinson, celle de SPSS).
# SPSS affiche ".200" quand p dépasse 0,200 (borne inférieure de la vraie
# valeur) : Python donne la valeur exacte approchée, d'où un chiffre plus élevé.
# Le test de Shapiro-Wilk, plus puissant pour n < 100, est ajouté pour information.

resultats = []
for var in ["IMC", "Tour_taille", "IAC", "RTH"]:
    x = df[var]
    q1, mediane, q3 = np.quantile(x, [0.25, 0.50, 0.75], method="weibull")
    ic = stats.t.interval(0.95, df=len(x) - 1, loc=x.mean(), scale=stats.sem(x))
    ks_stat, p_ks = lilliefors(x, dist="norm", pvalmethod="approx")
    p_shapiro = stats.shapiro(x).pvalue
    resultats.append({
        "Variable": var,
        "Médiane": round(mediane, 2),
        "Q1": round(q1, 2),
        "Q3": round(q3, 2),
        "Moyenne": round(x.mean(), 2),
        "Écart-type": round(x.std(), 2),
        "Min": round(x.min(), 2),
        "Max": round(x.max(), 2),
        "IC95 bas": round(ic[0], 2),
        "IC95 haut": round(ic[1], 2),
        "p K-S (Lilliefors)": round(p_ks, 3),
        "p Shapiro-Wilk": round(p_shapiro, 3),
    })

tableau_anthropo = pd.DataFrame(resultats)
print(tableau_anthropo.to_string(index=False))

# Histogrammes pour visualiser la distribution de chaque indice
fig, axes = plt.subplots(2, 2, figsize=(10, 8))
sns.histplot(df["IMC"], kde=True, ax=axes[0, 0])
sns.histplot(df["Tour_taille"], kde=True, ax=axes[0, 1])
sns.histplot(df["IAC"], kde=True, ax=axes[1, 0])
sns.histplot(df["RTH"], kde=True, ax=axes[1, 1])
plt.suptitle("Distribution des indices anthropométriques")
plt.tight_layout()
plt.savefig(DOSSIER_FIGURES / "fig_distributions_anthropo.png", dpi=150, bbox_inches="tight")
plt.show()


# %% 7. MODE DE VIE ET FACTEURS DE RISQUE (Tableau VII)

variables_mode_vie = ["Source_alimentaire", "Source_eau", "Conservation_alimentaire",
                      "Restaurant", "Alimentation_rapide", "conseil_dietetique",
                      "deplacement", "Alcool", "fumeurs", "activite_sportive",
                      "antecedents_familiaux", "sous_antihypertenseur"]

for var in variables_mode_vie:
    effectifs = df_lib[var].value_counts()
    pourcentages = (df_lib[var].value_counts(normalize=True) * 100).round(1)
    print(f"\n--- {var} ---")
    print(pd.DataFrame({"n": effectifs, "%": pourcentages}))


# %% 8. IAC SELON LE STATUT HYPERTENSIF : TEST DE MANN-WHITNEY (Tableau IX)
# L'IAC ne suit pas une loi normale (section 6) : on compare donc les deux
# groupes avec un test non paramétrique (U de Mann-Whitney).

iac_hta = df.loc[df["HTA"] == 1, "IAC"]
iac_non_hta = df.loc[df["HTA"] == 0, "IAC"]

# Rangs moyens, comme dans la sortie SPSS (calculés sur les participants
# dont le statut HTA est connu)
avec_hta = df[df["HTA"].notna()].copy()
avec_hta["rang_IAC"] = avec_hta["IAC"].rank()
print("Rang moyen hypertendus :", round(avec_hta.loc[avec_hta["HTA"] == 1, "rang_IAC"].mean(), 2))
print("Rang moyen non-hypertendus :", round(avec_hta.loc[avec_hta["HTA"] == 0, "rang_IAC"].mean(), 2))

# use_continuity=False reproduit la "Sig. asymptotique" de SPSS
test_mw = stats.mannwhitneyu(iac_hta, iac_non_hta, alternative="two-sided",
                             use_continuity=False)
print(f"U de Mann-Whitney = {test_mw.statistic}, p = {test_mw.pvalue:.3f}")

plt.figure(figsize=(5, 5))
sns.boxplot(x=df_lib["hta_mesuree"], y=df["IAC"], order=["Oui", "Non"])
plt.xlabel("HTA mesurée")
plt.ylabel("IAC (%)")
plt.title("IAC selon le statut hypertensif")
plt.savefig(DOSSIER_FIGURES / "fig_IAC_HTA.png", dpi=150, bbox_inches="tight")
plt.show()


# %% 9. CORRÉLATIONS, ANOVA ET KHI-DEUX (méthodes annoncées en II.9.4)
# Ces analyses sont décrites dans la méthodologie, mais leurs résultats
# n'apparaissent pas dans le chapitre Résultats. Elles sont ajoutées ici
# pour compléter la démarche.

# 9.1 Corrélation de Spearman entre indices d'adiposité et pression artérielle
for indice in ["IMC", "IAC", "RTH", "Tour_taille"]:
    for pression in ["PAS", "PAD"]:
        rho, p = stats.spearmanr(df[indice], df[pression], nan_policy="omit")
        print(f"{indice} et {pression} : rho = {rho:.3f}, p = {p:.3f}")

matrice = df[["IMC", "IAC", "RTH", "Tour_taille", "PAS", "PAD"]].corr(method="spearman")
plt.figure(figsize=(7, 6))
sns.heatmap(matrice, annot=True, fmt=".2f", cmap="RdBu_r", vmin=-1, vmax=1)
plt.title("Corrélations de Spearman")
plt.savefig(DOSSIER_FIGURES / "fig_correlations_spearman.png", dpi=150, bbox_inches="tight")
plt.show()

# 9.2 ANOVA à un facteur : PAS et PAD selon les catégories d'adiposité
# Le test de Kruskal-Wallis (équivalent non paramétrique) est donné en parallèle,
# car la PAS et la PAD ne suivent pas une loi normale.
categories = {"classe_IMC": df["classe_IMC"],
              "statut_IAC": df_lib["statut_ponderal_IAC"],
              "obesite_RTH": df_lib["obesi_abdo_RTH"]}

for nom, groupe in categories.items():
    for pression in ["PAS", "PAD"]:
        echantillons = [df.loc[groupe == g, pression].dropna() for g in groupe.dropna().unique()]
        f_stat, p_anova = stats.f_oneway(*echantillons)
        _, p_kw = stats.kruskal(*echantillons)
        print(f"{pression} selon {nom} : ANOVA F = {f_stat:.2f}, p = {p_anova:.3f} ; "
              f"Kruskal-Wallis p = {p_kw:.3f}")

# Moyennes de la PAS par classe d'IMC
print(df.groupby("classe_IMC", observed=True)[["PAS", "PAD"]].agg(["mean", "std", "count"]))

# 9.3 Khi-deux : catégories d'adiposité et HTA mesurée
for nom, groupe in categories.items():
    tableau = pd.crosstab(groupe, df_lib["hta_mesuree"])
    chi2, p, ddl, attendus = stats.chi2_contingency(tableau, correction=False)
    print(f"\n{nom} x HTA : khi-deux = {chi2:.3f}, ddl = {ddl}, p = {p:.3f}")
    print(tableau)
    if (attendus < 5).any():
        print("Attention : au moins un effectif théorique < 5, le khi-deux est peu fiable.")


# %% 10. RÉGRESSIONS LINÉAIRES MULTIPLES HIÉRARCHIQUES (Tableaux X et XI)
# Trois modèles emboîtés, comme sous SPSS (méthode "Entrée" par blocs) :
#   Modèle 1 : IAC
#   Modèle 2 : IAC + IMC
#   Modèle 3 : IAC + IMC + RTH

# Les participants sans mesure de pression artérielle sont exclus
# automatiquement par statsmodels (n = 81 au lieu de 82).

# 10.1 Modèles pour la PAS
pas_m1 = smf.ols("PAS ~ IAC", data=df).fit()
pas_m2 = smf.ols("PAS ~ IAC + IMC", data=df).fit()
pas_m3 = smf.ols("PAS ~ IAC + IMC + RTH", data=df).fit()

# Résumé complet du modèle 3 (équivalent du tableau "Coefficients" de SPSS)
print(pas_m3.summary())

# 10.2 Tableau récapitulatif (équivalent du "Récapitulatif des modèles" de SPSS)
recap_pas = pd.DataFrame({
    "Modèle": ["1 : IAC", "2 : IAC + IMC", "3 : IAC + IMC + RTH"],
    "R": [np.sqrt(pas_m1.rsquared), np.sqrt(pas_m2.rsquared), np.sqrt(pas_m3.rsquared)],
    "R²": [pas_m1.rsquared, pas_m2.rsquared, pas_m3.rsquared],
    "R² ajusté": [pas_m1.rsquared_adj, pas_m2.rsquared_adj, pas_m3.rsquared_adj],
    "Erreur std": [np.sqrt(pas_m1.mse_resid), np.sqrt(pas_m2.mse_resid), np.sqrt(pas_m3.mse_resid)],
    "F": [pas_m1.fvalue, pas_m2.fvalue, pas_m3.fvalue],
    "Sig. F": [pas_m1.f_pvalue, pas_m2.f_pvalue, pas_m3.f_pvalue],
})
print("\nTableau X : PAS")
print(recap_pas.round(3).to_string(index=False))

print("\nCoefficients B et p par modèle (PAS) :")
for nom, modele in [("Modèle 1", pas_m1), ("Modèle 2", pas_m2), ("Modèle 3", pas_m3)]:
    print(nom)
    print(pd.DataFrame({"B": modele.params, "p": modele.pvalues}).round(3))

# 10.3 Le gain apporté par chaque bloc (variation de R² et son test F)
# SPSS l'affiche dans "Changement de R-deux" quand on coche cette option.
print("\nTest de l'amélioration entre modèles emboîtés (PAS) :")
print(anova_lm(pas_m1, pas_m2, pas_m3))

# 10.4 Modèles pour la PAD (même démarche)
pad_m1 = smf.ols("PAD ~ IAC", data=df).fit()
pad_m2 = smf.ols("PAD ~ IAC + IMC", data=df).fit()
pad_m3 = smf.ols("PAD ~ IAC + IMC + RTH", data=df).fit()

recap_pad = pd.DataFrame({
    "Modèle": ["1 : IAC", "2 : IAC + IMC", "3 : IAC + IMC + RTH"],
    "R": [np.sqrt(pad_m1.rsquared), np.sqrt(pad_m2.rsquared), np.sqrt(pad_m3.rsquared)],
    "R²": [pad_m1.rsquared, pad_m2.rsquared, pad_m3.rsquared],
    "R² ajusté": [pad_m1.rsquared_adj, pad_m2.rsquared_adj, pad_m3.rsquared_adj],
    "Erreur std": [np.sqrt(pad_m1.mse_resid), np.sqrt(pad_m2.mse_resid), np.sqrt(pad_m3.mse_resid)],
    "F": [pad_m1.fvalue, pad_m2.fvalue, pad_m3.fvalue],
    "Sig. F": [pad_m1.f_pvalue, pad_m2.f_pvalue, pad_m3.f_pvalue],
})
print("\nTableau XI : PAD")
print(recap_pad.round(3).to_string(index=False))

print("\nCoefficients B et p par modèle (PAD) :")
for nom, modele in [("Modèle 1", pad_m1), ("Modèle 2", pad_m2), ("Modèle 3", pad_m3)]:
    print(nom)
    print(pd.DataFrame({"B": modele.params, "p": modele.pvalues}).round(3))

print("\nTest de l'amélioration entre modèles emboîtés (PAD) :")
print(anova_lm(pad_m1, pad_m2, pad_m3))

# 10.5 Vérification des hypothèses du modèle 3 (PAS)
# a) Multicolinéarité : facteur d'inflation de la variance (VIF), à comparer à 5 ou 10
X = pas_m3.model.exog
noms = pas_m3.model.exog_names
for i in range(1, len(noms)):  # on saute la constante
    print(f"VIF {noms[i]} = {variance_inflation_factor(X, i):.2f}")

# b) Normalité des résidus
residus = pas_m3.resid
print("Shapiro-Wilk sur les résidus : p =", round(stats.shapiro(residus).pvalue, 3))

# c) Homoscédasticité : résidus en fonction des valeurs prédites
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
axes[0].scatter(pas_m3.fittedvalues, residus)
axes[0].axhline(0, color="red", linestyle="--")
axes[0].set_xlabel("Valeurs prédites de la PAS")
axes[0].set_ylabel("Résidus")
axes[0].set_title("Résidus vs valeurs prédites")
stats.probplot(residus, dist="norm", plot=axes[1])
axes[1].set_title("Diagramme Q-Q des résidus")
plt.tight_layout()
plt.savefig(DOSSIER_FIGURES / "fig_hypotheses_regression_PAS.png", dpi=150, bbox_inches="tight")
plt.show()

# d) Visualisation de la relation principale : PAS en fonction de l'IMC
plt.figure(figsize=(6, 4))
sns.regplot(x="IMC", y="PAS", data=df, line_kws={"color": "red"})
plt.title("PAS en fonction de l'IMC")
plt.savefig(DOSSIER_FIGURES / "fig_PAS_IMC.png", dpi=150, bbox_inches="tight")
plt.show()


# %% 11. CONCENTRATIONS EN MÉTAUX LOURDS (feuille "Métaux" du fichier Excel)
# La feuille contient 30 échantillons avec les concentrations en Cd, Mn et Pb
# (mg/100 g). Les valeurs "trace" sont sous la limite de détection : on les
# met en valeur manquante pour le calcul.
#
# LIMITE : le fichier ne précise ni l'aliment de chaque échantillon (niébé,
# baobab, kelen kelen), ni la quantité consommée (IR, g/jour), ni le lien
# entre échantillon et participant. Les apports journaliers (Tableau VIII)
# et les régressions polynomiales (Tableaux XII à XXVII) ne peuvent donc
# pas être reproduits avec les données fournies.

metaux = pd.read_excel(FICHIER_XLSX, sheet_name="Métaux")
metaux = metaux.dropna(axis=1, how="all")  # supprime les colonnes vides
metaux.columns = ["code", "Cd_mg_100g", "Mn_mg_100g", "Pb_mg_100g"]

for col in ["Cd_mg_100g", "Mn_mg_100g", "Pb_mg_100g"]:
    metaux[col] = pd.to_numeric(metaux[col], errors="coerce")  # "trace" devient NaN

print(metaux.describe())
print("\nNombre de valeurs 'trace' par métal :")
print(metaux[["Cd_mg_100g", "Mn_mg_100g", "Pb_mg_100g"]].isna().sum())

# Normalité des concentrations (Kolmogorov-Smirnov avec correction de Lilliefors)
for col in ["Cd_mg_100g", "Mn_mg_100g"]:
    x = metaux[col].dropna()
    print(f"{col} : n = {len(x)}, p K-S (Lilliefors) = {lilliefors(x, pvalmethod="approx")[1]:.3f}")

# Exemple de structure pour la régression polynomiale (à utiliser quand la
# base reliant chaque participant à son apport en métal sera disponible) :
#   modele = smf.ols("PAS ~ Cd_apport + I(Cd_apport**2) + I(Cd_apport**3)", data=base).fit()

# %% [markdown]
# ## 12. Concordance avec le mémoire (analyse faite à partir de l'Excel seul)
#
# **Résultats identiques au mémoire** : sexe, âge, statut matrimonial, religion,
# revenu, matériaux du mur ; classes d'IMC (57,32 % surpoids, 42,68 % obèses) ;
# IMC, tour de taille et RTH du Tableau VI ; habitudes alimentaires, alcool,
# antécédents familiaux et conseil diététique du Tableau VII.
#
# **Légers écarts** dus à un seul participant (code 89) dont la pression
# artérielle manque dans l'Excel mais figure dans la base SPSS (n = 81 au lieu
# de 82) : HTA mesurée 46,91 % (46,34 %), PAS médiane 133 (133,5), OR 0,997
# (1,036), p du khi-deux inchangé (1,000).
#
# **Écarts importants, liés à l'IAC** : l'IAC de l'Excel a été calculé avec une
# taille déduite du poids (IMC fixé à 25). Dans la base SPSS, l'IAC de
# 46 participants a une valeur différente, souvent supérieure de 2, 3, 10, 20 ou
# 30 points avec les mêmes décimales. Avec l'IAC de l'Excel :
#   - IAC médian 25,95 (32,35 dans le mémoire) ; obèses selon l'IAC 26,83 % (31,71 %) ;
#   - Mann-Whitney IAC selon l'HTA : p = 0,060 (0,225) ;
#   - régression PAS : R² du modèle 3 = 0,131 (0,147), IMC B = 1,372, p = 0,016 ;
#   - régression PAD : R² du modèle 3 = 0,211 (0,195), IMC p < 0,001.
# La conclusion principale ne change pas : l'IMC reste le seul prédicteur
# significatif de la PAS et de la PAD ; l'IAC et le RTH ne le sont pas.
#
# **Autres écarts liés à des codes corrigés dans SPSS mais pas dans l'Excel** :
# scolarité (5 codes "5"), ethnie (codes 7 et 21), profession (code 0),
# déplacement (code 5) et source d'eau (38 codes "5" non documentés).
#
# **Non reproductibles avec l'Excel** : HTA déclarée (variable absente) ;
# Tableau VIII et Tableaux XII à XXVII (pas de lien entre échantillons de
# métaux, aliments et participants).
