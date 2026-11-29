# ensim-trader-baha

## Tableau de bord

[Ouvrir le tableau de bord](https://affes-bi.github.io/ensim-trader-baha/dashboard.html)

Ce tableau de bord m'aide à suivre et à justifier mes ordres d'achat et de vente sur les
produits A, B et C du marché ENSIM Trade Center. Il montre la décision du moment et sa
raison, les prix observés face à mon modèle, ma performance et mon risque (drawdown,
volatilité) face aux trois traders aléatoires, un backtest et le journal des décisions.
Les prix viennent des fichiers JSON publics de l'organisateur. `scripts/algorithm.py`
ajuste une tendance et un cycle sur les prix passés, puis écrit `decision.json`. Une
GitHub Action est programmée pour le relancer toutes les 30 minutes. Le backtest est une
simulation, produite par `scripts/backtest.py`, et non des gains réels.

[Page de test des flux](https://affes-bi.github.io/ensim-trader-baha/) (vérification demandée
par le manuel).

## Rapport

[Consulter mon rapport](REPORT.md)
