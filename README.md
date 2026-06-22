# GéoTerrain v2 — Sorties géologiques collaboratives

Version collaborative multi-utilisateurs de GéoTerrain : un chef d'équipe
crée une sortie, son équipe le rejoint avec un code, chacun propose ses
observations, le chef valide, puis génère le rapport Word/Excel final.

## Fonctionnalités

- Comptes utilisateurs (téléphone + mot de passe)
- Sessions terrain avec code de connexion (ex. `GT-X7K2`)
- Propositions par membre + discussion par affleurement + validation par le chef
- GPS automatique et saisie manuelle des coordonnées
- Boussole intégrée pour la direction des failles
- Croquis tactile avec motifs géologiques (granite, schiste, calcaire...)
- Rapport Word avec rose des directions et croquis intégrés
- Export Excel (positions, affleurements, données structurales, équipe)
- Statistiques (roches les plus observées, carte des positions) et recherche

## Tester en local (avant mise en ligne)

Voir les instructions détaillées fournies séparément. En résumé :

```
python -m venv venv
venv\Scripts\activate          (Windows)
pip install -r requirements.txt
python app.py
```

Puis ouvrir http://127.0.0.1:5001 dans le navigateur.

## Notes

- La base de données SQLite se crée automatiquement au premier lancement
  dans `instance/geoterrain.db`.
- Les photos et croquis sont stockés dans `static/uploads/<id_session>/`.
- Les rapports générés sont temporairement écrits dans `rapports_generes/`.
