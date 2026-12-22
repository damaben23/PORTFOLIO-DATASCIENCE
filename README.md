# Portfolio de Benjamin Dama

Site statique (HTML, CSS, JavaScript sans dépendance), prévu pour Vercel.

```
index.html              accueil : présentation, travaux, parcours, publications
projets/hta.html        étude 01 : pression artérielle et adiposité (Kaélé)
projets/covid.html      étude 02 : préparation au COVID-19 (module /api en direct)
projets/ame.html        étude 03 : allaitement maternel exclusif (Sangmélima)
assets/                 feuille de style, graphiques SVG (charts.js), images
code/                   scripts d'analyse publiés (sans les données)
api/                    emplacement de la fonction Python reliée à Kobo
vercel.json             configuration Vercel
```

## Aperçu local

    python3 -m http.server 8000

puis ouvrir http://localhost:8000. Le module « Données en direct » affiche
un message tant que l'API n'est pas déployée : c'est le comportement prévu.

## Déploiement

1. Créer un dépôt GitHub et y pousser le contenu de ce dossier.
2. Dans Vercel, importer le dépôt (aucune commande de build, dossier racine `/`).
3. Déclarer la variable d'environnement `KOBO_TOKEN` quand l'API sera ajoutée.

Les données brutes ne doivent jamais être ajoutées au dépôt.
