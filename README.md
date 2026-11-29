# ENSIM Trade Center — trader

| Fichier | Rôle |
|---|---|
| `decision.json` | La décision lue par le marché à chaque tick |
| `scripts/algorithm.py` | Calcule le signal, écrit la décision et le journal |
| `scripts/backtest.py` | Compare les signaux sur le passé |
| `.github/workflows/auto_decide.yml` | Exécution toutes les 30 minutes |
| `docs/dashboard.html` | Tableau de bord |
| `docs/index.html` | Test des flux (sanity check) |
| `REPORT.md` | Rapport |

## Lancer en local

    pip install requests numpy
    python scripts/algorithm.py
    python scripts/backtest.py
    python -m http.server 8765 --directory docs

Puis ouvrir http://localhost:8765/dashboard.html

## Mise en ligne

1. Créer un dépôt GitHub **public** et y pousser ce dossier (branche `main`).
2. Envoyer à l'organisateur l'URL
   `https://raw.githubusercontent.com/<utilisateur>/<depot>/main/decision.json`
3. Reporter l'identifiant reçu dans `TRADER_ID` (`scripts/algorithm.py`).
4. Settings → Actions → General → Workflow permissions → Read and write → Save.
5. Onglet Actions → « Auto decide » → Run workflow.
6. Settings → Pages → branche `main`, dossier `/docs`.
