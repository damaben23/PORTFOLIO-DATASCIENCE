# Emplacement de l'API (projet 2, préparation COVID-19)

Ce dossier accueillera la fonction Python serverless développée à part
(connexion au formulaire Kobo). Vercel traite chaque fichier `api/*.py`
comme une fonction ; les dépendances vont dans `requirements.txt` à la
racine du site.

## Contrat attendu par la page `projets/covid.html`

Requête : `GET /api/preparation`

Réponse JSON (agrégats uniquement, aucune donnée identifiante) :

```json
{
  "mise_a_jour": "2026-12-21T18:00:00Z",
  "n_structures": 73,
  "global": { "avant": 49.3, "apres": 66.5 },
  "piliers": [
    { "nom": "Coordination", "avant": 38.7, "apres": 60.7, "n": 73 },
    { "nom": "Surveillance", "avant": 58.9, "apres": 94.5, "n": 73 }
  ]
}
```

Les scores sont des pourcentages (0 à 100). Si l'API ne répond pas dans les
12 secondes ou renvoie une erreur, la page affiche un message et conserve
les résultats de référence.

Variable d'environnement à déclarer dans Vercel : `KOBO_TOKEN`
(jamais dans le code ni dans le dépôt).

## Fonction livrée : `preparation.py`

Bibliothèque standard Python uniquement : aucun `requirements.txt` n'est nécessaire.

Champs renvoyés en plus du contrat :

- `source` : `"kobo"` (données en direct) ou `"reference"` (repli) ;
- `piliers[].n_apres` : effectif après (`n` est l'effectif avant ; ils diffèrent pour les points d'entrée) ;
- `derniere_soumission` : date de la dernière soumission Kobo.

Comportement :

- jeton présent et Kobo joignable : code 200, résultats recalculés, cache Vercel d'une heure ;
- jeton absent, refusé ou Kobo injoignable : code 503 avec les résultats de référence
  et un champ `erreur` (type d'erreur seulement, jamais le jeton). La page affiche alors
  son message d'indisponibilité et garde ses chiffres.

Variables facultatives : `KOBO_SERVER` (défaut `https://kf.kobotoolbox.org`),
`KOBO_ASSET` (défaut : identifiant du formulaire de l'enquête).

Règles de restructuration appliquées aux soumissions brutes (validées le 21/12/2026) :
le niveau déclaré dans Kobo n'est pas fiable (18 « Regional » dans l'export brut, dont
9 coordonnateurs CERPLE). Chaque répondant est classé d'après sa fonction : CERPLE ou
coordonnateur régional = délégation régionale ; fonction de formation sanitaire = exclu ;
autre répondant déclaré régional sans fonction de district = exclu ; sinon district.
Un répondant par district (chef de district, puis CBH, puis point focal surveillance,
puis réponse la plus complète). Vérifié sur l'export brut : 73 structures, 49,3 % → 66,5 %,
identique au script `01_restructuration_nrd.py`.
