"""
API serverless (Vercel) : GET /api/preparation

Préparation du système de santé camerounais à la COVID-19.
La fonction lit les soumissions du formulaire KoboToolbox, reconstruit
la base à une ligne par structure (mêmes règles que 01_restructuration_nrd.py),
calcule les scores par pilier avant et après, et ne renvoie que des agrégats.

Variables d'environnement (à déclarer dans Vercel, jamais dans le code) :
  KOBO_TOKEN   jeton d'API Kobo (obligatoire pour les données en direct)
  KOBO_SERVER  facultatif, par défaut https://kf.kobotoolbox.org
  KOBO_ASSET   facultatif, par défaut l'identifiant du formulaire de l'enquête

Sans jeton, ou si Kobo ne répond pas, la fonction renvoie le code 503
avec les résultats de référence (source = "reference") : la page garde
alors ses chiffres publiés et affiche que l'API est indisponible.

Bibliothèque standard uniquement : aucune dépendance à installer.
"""

import json
import os
import re
import unicodedata
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler

KOBO_SERVER = os.environ.get("KOBO_SERVER", "https://kf.kobotoolbox.org").rstrip("/")
KOBO_ASSET = os.environ.get("KOBO_ASSET", "aDknxkCwy7ZWMjerCqNjTW")
DELAI_KOBO = 9  # secondes : la page abandonne au bout de 12 s

# ----------------------------------------------------------------------
# 1. Résultats de référence (base restructurée du 21/12/2026, 73 structures)
#    Produits par 01_restructuration_nrd.py sur l'export Kobo.
# ----------------------------------------------------------------------
REFERENCE = {
    "source": "reference",
    "mise_a_jour": "2026-12-21T17:30:00Z",
    "n_structures": 73,
    "global": {"avant": 49.3, "apres": 66.5},
    "piliers": [
        {"nom": "Coordination", "avant": 38.7, "apres": 60.7, "n": 73, "n_apres": 73},
        {"nom": "Surveillance", "avant": 58.9, "apres": 94.5, "n": 73, "n_apres": 73},
        {"nom": "Équipes d'intervention rapide", "avant": 65.7, "apres": 82.2, "n": 23, "n_apres": 23},
        {"nom": "Points d'entrée", "avant": 50.4, "apres": 60.2, "n": 72, "n_apres": 71},
        {"nom": "Prise en charge des cas", "avant": 42.1, "apres": 50.0, "n": 73, "n_apres": 73},
        {"nom": "Logistique", "avant": 51.9, "apres": 61.8, "n": 73, "n_apres": 73},
    ],
}

# ----------------------------------------------------------------------
# 2. Questions utilisées, repérées par leur libellé dans le formulaire
#    (l'API Kobo renvoie des noms de variables : on passe par les libellés
#    pour retrouver les mêmes questions que dans l'export Excel)
# ----------------------------------------------------------------------
LIB_CONSENTEMENT = "Hello, do you agree to participate in the PREPAREDNESS OF CAMEROON HEALTH SYSTEM TO COVID-19 PANDEMIC survey?"
LIB_QUESTIONNAIRE = "Level"
LIB_NIVEAU = "Health pyramid level"
LIB_REGION = "region"
LIB_DISTRICT = "district"
LIB_FONCTION = "Function"

# Pilier : (questions avant mars 2020, questions au moment de l'enquête)
PILIERS = [
    ("Coordination", [
        "1.  Were there preparedness and response plans to potential outbreaks ?",
        "2.  Did you have a functional multi-sectoral coordination mechanism ?",
        "3.  Did you have a functional Public Health Emergency Operations Centre (PHEOC) ?",
        "4.  Was there an existing mechanism for funds mobilization for COVID-19 management?",
        "5.   Was there a database of human resources available for emergency response?",
        "6. Were the COVID-19 case definition and surveillance tools available at national/regional/district level/health facilities?",
    ], [
        "1.  Are there preparedness and response plans to potential outbreaks",
        "2.  Do you have a functional multi-sectoral coordination mechanism ?",
        "3. Do you have a functional Public Health Emergency Operations Centre (PHEOC)?",
        "4.  Is there an existing mechanism for funds mobilization for COVID-19 management?",
        "5.   Is there a database of human resources available for emergency response?",
        "6. Are the COVID-19 case definition and surveillance tools available at national/regional/district level/health facilities?",
    ]),
    ("Surveillance", [
        "5.  Were the COVID-19 case definition and surveillance tools available before March 2020 at your level ?",
    ], [
        "5.  Are the COVID-19 case definition and surveillance tools available at your level ?",
    ]),
    ("Équipes d'intervention rapide", [
        "1. Were there multi-sectoral and multi-disciplinary RRTs trained at the national/regional/district level?",
        "2.  Were RRTs trained for respiratory outbreak investigations?",
        "3.  Were there guidelines and SOPs (standard operating procedures) for contact tracing of respiratory diseases",
        "4.  Was the RRT trained in collecting biological samples for respiratory pathogens?",
        "5.  Did the RRT have access to appropriate PPE (Personal protective equipment)?",
    ], [
        "1. Are there multi-sectoral and multi-disciplinary RRTs trained in your national/regional/district level?",
        "2.  Are RRTs trained for respiratory outbreak investigations?",
        "3.  Are there guidelines and SOPs (standard operating procedures) for contact tracing of respiratory diseases",
        "4.  Is the RRT trained in collecting biological samples for respiratory pathogens?",
        "5.  Does the RRT have access to appropriate PPE (Personal protective equipment)?",
    ]),
    ("Points d'entrée", [
        "1.  Was there a public health emergency plan  in your national/regional/district level at all PoEs ?",
        "2.  Were staff  trained on appropriate measures to handle sick passengers detected at all PoEs?",
        "3.  Were PPE (Personal protective equipment)  to assess ill travelers available at all PoE?",
        "4.  Was there an isolation unit  for the isolation of suspected cases at all PoE?",
        "5.  Was there a mechanism in place to transport suspected cases to designated hospitals at all PoE?",
    ], [
        "1. Is there a public health emergency plan at your national/regional/district level at all PoEs?",
        "2.  Are staff trained on appropriate measures to handle sick passengers detected at all PoEs?",
        "3.  Are PPE (Personal protective equipment) to assess ill travelers available at all PoE?",
        "4. Is there an isolation unit for the isolation of suspected cases at all PoEs?",
        "5. Is there a mechanism in place to transport suspected cases to designated hospitals at all PoEs?",
    ]),
    ("Prise en charge des cas", [
        "1.  Did the country/region/district have an ambulance service dedicated to transporting suspected respiratory pathogen patients?",
        "2.  Were there referral health facilities responsible for providing care to suspected respiratory pathogen patients?",
    ], [
        "1.  Does the country/region/district have an ambulance service dedicated to transporting suspected respiratory pathogen patients?",
        "2.  Are there referral health facilities responsible for providing care to suspected respiratory pathogen patients?",
    ]),
    ("Logistique", [
        "1.  Was there a Logistics and Procurement focal point in the country/Region/District assigned to the response?",
        "2.  Was there a procurement mechanism in place in the country/Region/District?",
        "3.  Was there sufficient storage capacity in the country/Region/District (with temperature control and cold chain)?",
        "4.  Was there an inventory management system available in the country/ Region/District?",
        "5.  Was there a transport and distribution system available in the country (supply)?",
        "6.  Was there a mechanism for transporting people or patients ?",
        "7.  Did the country/region/district have the capacity to set up an isolation and treatment unit if necessary?",
        "8.  Were there any cars that could be used for emergency response?",
    ], [
        "1.  Is there a Logistics and Procurement focal point in the country/Region/District assigned to the response?",
        "2.  Is there a procurement mechanism in place in the country/Region/District?",
        "3.  Is there sufficient storage capacity in the country/Region/District (with temperature control and cold chain)?",
        "4.  Is there an inventory management system available in the country/ Region/District?",
        "5.  Is there a transport and distribution system available in the country (supply)?",
        "6.  Is there a mechanism for transporting people or patients ?",
        "7.  Does the country/region/district have the capacity to set up an isolation and treatment unit if necessary?",
        "8.  Are there any cars that could be used for emergency response?",
    ]),
]

CODAGE = {"yes": 1.0, "partially": 0.5, "no": 0.0}
MOTIF_FOSA = r"direct|surveillant|discipline|technicien|consultant|^sg$"


def cle(texte):
    """Clé de comparaison d'un libellé : minuscules, espaces réduits."""
    return re.sub(r"\s+", " ", str(texte)).strip().lower()


def normaliser(texte):
    """Nom de district comparable : sans accents, espaces ni ponctuation."""
    texte = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", texte)


# ----------------------------------------------------------------------
# 3. Lecture de Kobo (API v2)
# ----------------------------------------------------------------------
def lire_json(url, jeton):
    requete = urllib.request.Request(url, headers={"Authorization": "Token " + jeton,
                                                   "Accept": "application/json"})
    with urllib.request.urlopen(requete, timeout=DELAI_KOBO) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def lire_kobo(jeton):
    """Renvoie (structure du formulaire, liste des soumissions)."""
    base = f"{KOBO_SERVER}/api/v2/assets/{KOBO_ASSET}"
    formulaire = lire_json(base + "/?format=json", jeton)
    soumissions = []
    url = base + "/data/?format=json&limit=1000"
    while url:
        page = lire_json(url, jeton)
        soumissions.extend(page.get("results", []))
        url = page.get("next")
    return formulaire, soumissions


def dictionnaire(formulaire):
    """
    Pour chaque libellé de question : la liste des chemins Kobo (xpath) qui le portent,
    et pour les questions à choix, la correspondance code -> libellé du choix.
    """
    contenu = formulaire.get("content", {})
    choix = {}
    for c in contenu.get("choices", []):
        libelle = c.get("label")
        libelle = libelle[0] if isinstance(libelle, list) and libelle else libelle
        choix.setdefault(c.get("list_name"), {})[str(c.get("name"))] = str(libelle or c.get("name"))

    chemins, codes = {}, {}
    groupes = []
    for q in contenu.get("survey", []):
        type_q = str(q.get("type", ""))
        nom = q.get("name") or q.get("$autoname")
        if type_q in ("begin_group", "begin group", "begin_repeat", "begin repeat"):
            groupes.append(nom)
            continue
        if type_q in ("end_group", "end group", "end_repeat", "end repeat"):
            if groupes:
                groupes.pop()
            continue
        xpath = q.get("$xpath") or "/".join([g for g in groupes if g] + [nom])
        libelles = q.get("label") or [nom]
        if not isinstance(libelles, list):
            libelles = [libelles]
        for lib in libelles:
            chemins.setdefault(cle(lib), []).append(xpath)
        if q.get("select_from_list_name"):
            codes[xpath] = choix.get(q["select_from_list_name"], {})
        if nom:
            chemins.setdefault(cle(nom), []).append(xpath)
    return chemins, codes


def valeur(soumission, libelle, chemins, codes):
    """Réponse (libellé du choix si question à choix) ; None si absente."""
    for xpath in chemins.get(cle(libelle), []):
        brut = soumission.get(xpath)
        if brut not in (None, ""):
            return codes.get(xpath, {}).get(str(brut), str(brut))
    return None


# ----------------------------------------------------------------------
# 4. Restructuration : une ligne par structure (règles validées le 21/12/2026)
# ----------------------------------------------------------------------
def rang_fonction(f):
    if re.search(r"dmo|chd|^cds|chef d[eu] district|chief of health district|district medical|district manager", f):
        return 1
    if re.search(r"cbh|cbs|bureau", f):
        return 2
    if "surveillance" in f:
        return 3
    return 4


def restructurer(soumissions, chemins, codes):
    lignes = []
    for s in soumissions:
        v = lambda lib: valeur(s, lib, chemins, codes)
        if str(v(LIB_CONSENTEMENT) or "").strip().lower() != "yes":
            continue
        if not str(v(LIB_QUESTIONNAIRE) or "").strip().upper().startswith("NATIONAL"):
            continue
        lignes.append({
            "soumission": s,
            "niveau": str(v(LIB_NIVEAU) or "").strip(),
            "region": str(v(LIB_REGION) or "").strip(),
            "district": normaliser(v(LIB_DISTRICT) or ""),
            "fonction": str(v(LIB_FONCTION) or "").strip().lower(),
            "date": str(s.get("_submission_time", "")),
            "nb_reponses": sum(1 for k, x in s.items() if not k.startswith("_") and x not in (None, "", [])),
        })

    # Dans Kobo, le niveau déclaré n'est pas fiable (un seul bras pour tous) : 18 « Regional »
    # dans l'export brut, dont 9 seulement sont des coordonnateurs CERPLE. On classe donc
    # chaque répondant d'après sa fonction (mêmes résultats que la base corrigée à la main) :
    #   - coordonnateur CERPLE ou coordonnateur régional -> délégation régionale
    #   - fonction de formation sanitaire (directeur, surveillant...) -> exclu (décision a)
    #   - déclaré « Regional » sans fonction de district (ex. data manager) -> exclu (décision c)
    #   - sinon -> district
    regionaux, districts = [], []
    for l in lignes:
        f = l["fonction"]
        if re.search(r"cerple|r[ée]gional coordinator", f):
            regionaux.append(l)
        elif re.search(MOTIF_FOSA, f):
            continue
        elif l["niveau"] == "Regional" and rang_fonction(f) == 4:
            continue
        else:
            districts.append(l)

    retenus = {}
    # b) Un répondant par district : chef de district, puis réponse la plus complète, puis la plus ancienne
    for l in sorted(districts, key=lambda l: (rang_fonction(l["fonction"]), -l["nb_reponses"], l["date"])):
        retenus.setdefault(("District", l["region"], l["district"]), l)
    for l in sorted(regionaux, key=lambda l: l["date"]):
        retenus.setdefault(("Regional", l["region"]), l)
    return list(retenus.values())


# ----------------------------------------------------------------------
# 5. Scores : Oui = 1, Partiellement = 0,5, Non = 0 ; pilier = moyenne x 100
# ----------------------------------------------------------------------
def moyenne(valeurs):
    valeurs = [x for x in valeurs if x is not None]
    return sum(valeurs) / len(valeurs) if valeurs else None


def calculer(structures, chemins, codes):
    resultat = {"piliers": []}
    globaux = {"avant": [], "apres": []}
    scores = {}  # (index structure, période) -> scores des piliers

    for nom, q_avant, q_apres in PILIERS:
        ligne = {"nom": nom}
        for periode, questions in (("avant", q_avant), ("apres", q_apres)):
            valeurs_pilier = []
            for i, st in enumerate(structures):
                items = [CODAGE.get(str(valeur(st["soumission"], q, chemins, codes) or "").strip().lower())
                         for q in questions]
                m = moyenne(items)
                score = None if m is None else m * 100
                scores.setdefault((i, periode), []).append(score)
                if score is not None:
                    valeurs_pilier.append(score)
            ligne[periode] = round(moyenne(valeurs_pilier), 1) if valeurs_pilier else None
            ligne["n" if periode == "avant" else "n_apres"] = len(valeurs_pilier)
        resultat["piliers"].append(ligne)

    # Score global = moyenne des piliers renseignés pour chaque structure
    for (i, periode), liste in scores.items():
        g = moyenne(liste)
        if g is not None:
            globaux[periode].append(g)
    resultat["global"] = {p: round(moyenne(v), 1) if v else None for p, v in globaux.items()}
    resultat["n_structures"] = len(structures)
    return resultat


def construire_reponse():
    jeton = os.environ.get("KOBO_TOKEN", "").strip()
    if not jeton:
        return 503, dict(REFERENCE, erreur="KOBO_TOKEN absent")
    try:
        formulaire, soumissions = lire_kobo(jeton)
        chemins, codes = dictionnaire(formulaire)
        structures = restructurer(soumissions, chemins, codes)
        if not structures:
            return 503, dict(REFERENCE, erreur="aucune structure exploitable")
        resultat = calculer(structures, chemins, codes)
        dates = [s.get("_submission_time") for s in soumissions if s.get("_submission_time")]
        resultat["source"] = "kobo"
        resultat["derniere_soumission"] = max(dates) if dates else None
        resultat["mise_a_jour"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return 200, resultat
    except Exception as e:  # réseau, jeton refusé, format inattendu
        # Le message d'erreur ne contient jamais le jeton
        return 503, dict(REFERENCE, erreur=type(e).__name__)


# ----------------------------------------------------------------------
# 6. Point d'entrée Vercel
# ----------------------------------------------------------------------
class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, corps = construire_reponse()
        contenu = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        # Cache d'une heure sur le réseau Vercel : Kobo n'est pas interrogé à chaque visite
        self.send_header("Cache-Control", "public, s-maxage=3600, stale-while-revalidate=86400" if code == 200 else "no-store")
        self.end_headers()
        self.wfile.write(contenu)
