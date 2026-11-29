# Rapport — ENSIM Trade Center (côté trader)

## 1. La décision à prendre

À chaque tick, choisir pour les produits A, B et C une valeur dans [-1, +1]
(vendre ou acheter jusqu'à 100 unités), écrite dans `decision.json`.

**Actions exclues avant toute comparaison :**

- vendre un produit que je ne détiens pas ;
- acheter en descendant sous la réserve de 50 d'argent ;
- trader quand le modèle n'est pas fiable (moins de 40 ticks, ou R² < 0,80).

## 2. Objectif et compromis

L'objectif n'est pas seulement la valeur finale. Je regarde quatre mesures :
rendement, volatilité par tick, pire drawdown, et écart aux trois traders de
référence. Le critère de choix est le **rapport rendement / risque**, avec le
drawdown comme garde-fou.

Compromis acceptés :

- le signal est proportionnel à la variation prévue (et non « tout ou rien ») :
  je mise moins quand l'avantage attendu est faible ;
- sous 0,5 % de variation prévue, je conserve ;
- je renonce à trader en début d'historique, faute de preuve suffisante.

## 3. Les données

Historique du 08/09/2026 au 29/11/2026 : 393 ticks, 3 produits.

| Produit | Cycle estimé | Tendance | R² du modèle |
|---|---|---|---|
| A | ≈ 48 ticks | stable | 0,98 |
| B | ≈ 96 ticks | hausse | 0,99 |
| C | ≈ 24 ticks | baisse | 1,00 |

Le workflow du marché est programmé toutes les heures, mais les derniers ticks
observés sont espacés de plusieurs heures. Je raisonne donc en **ticks**, pas en
heures.

## 4. Le signal

Pour chaque produit, sur les seuls prix observés :

    prix(t) = (a + b·t) + (c + d·t)·sin(2πt/P) + (e + f·t)·cos(2πt/P)

1. Pour chaque période P de 8 à 200 ticks (au plus les 2/3 de l'historique),
   les coefficients a…f sont calculés par moindres carrés.
2. Je garde la période dont l'erreur est la plus faible.
3. Je prévois un quart de cycle à l'avance. L'ordre étant exécuté au **prochain**
   tick, je compare la moyenne prévue ensuite au prix prévu à ce tick.
4. signal = variation prévue / 4 %, borné à [-1, +1].

**Pourquoi ce choix :** les graphiques montrent une tendance linéaire et un cycle
régulier, dont l'amplitude évolue avec le niveau. Une moyenne mobile ou un
lissage sont en retard sur un cycle : ils achètent près des sommets et vendent
près des creux. Le modèle saisonnier anticipe les retournements.

Le code public du marché montre qu'un prix mélange une tendance
cyclique, l'effet de la demande et du bruit. Les paramètres sont secrets et sont
estimés ici à partir des prix observés uniquement.

## 5. Évaluation (backtest)

Simulation à partir du tick 60, capital initial de 1000 d'argent et 1000 unités
de chaque produit. Chaque décision ne voit que le passé.
Reproduire avec `python scripts/backtest.py`.

| Stratégie | Valeur finale | Rendement | Volatilité | Pire drawdown | Rdt / risque |
|---|---|---|---|---|---|
| **Saisonnier** | **43 264** | **+154,8 %** | 0,97 % | **-6,9 %** | **0,295** |
| Retour à la moyenne | 31 886 | +87,8 % | 0,84 % | -14,2 % | 0,229 |
| Bollinger | 23 563 | +38,8 % | 0,87 % | -16,7 % | 0,117 |
| random_buyer* | 20 344 | +19,8 % | 1,19 % | -18,8 % | 0,051 |
| Ne rien faire | 20 160 | +18,7 % | 1,13 % | -17,8 % | 0,051 |
| random_trader* | 19 152 | +12,8 % | 1,02 % | -18,1 % | 0,039 |
| random_seller* | 17 351 | +2,2 % | 0,18 % | -3,9 % | 0,037 |
| Momentum | 16 198 | -4,6 % | 1,18 % | -24,5 % | -0,006 |
| Moyenne mobile | 13 754 | -19,0 % | 1,20 % | -35,0 % | -0,047 |
| Lissage exponentiel | 11 381 | -33,0 % | 1,23 % | -45,1 % | -0,091 |

\* moyenne de 200 tirages aléatoires.

Lecture : `random_seller` est moins risqué, car il finit entièrement en argent,
mais il ne gagne presque rien. Les méthodes qui suivent la tendance perdent,
celles qui parient sur le retour gagnent : cohérent avec un marché cyclique.
Les autres techniques ont été testées avec un seul réglage chacune : le tableau
ne prouve pas qu'aucun autre réglage ne ferait mieux.

### Robustesse

- Décision en retard d'un tick : 39 417, drawdown -8,6 %.
- Horizon (fraction de cycle) 0,125 / 0,25 / 0,375 : 34 768 / 43 264 / 49 416.
- Seuil de signal plein 2 % / 4 % / 8 % : 43 954 / 43 264 / 40 874.
- Zone morte 0 / 0,5 % / 2 % : 43 286 / 43 264 / 43 131.

L'horizon 0,375 fait mieux sur ce passé. Je garde 0,25 : choisir le meilleur
réglage après coup serait du sur-ajustement. C'est le paramètre le plus sensible.

## 6. Limites

- La **famille** de modèle a été choisie après avoir vu tout l'historique : le
  backtest est probablement optimiste.
- Mon propre effet sur la demande, donc sur les prix, n'est pas simulé.
- Si l'organisateur change un prix ou la formule, le modèle se trompera pendant
  un moment. Le seuil de R² ne détecte que les ruptures importantes. Il faut
  surveiller l'écart prix / modèle sur le dashboard.
- Si beaucoup de traders suivent le même cycle, les prix peuvent se déformer.
- `apply_budget_guard` (fourni) juge un produit à la fois ; `main` déduit donc
  les dépenses prévues avant de passer au produit suivant. L'argent des ventes
  du même tick n'est pas compté (choix prudent).
- La comparaison au classement général est faussée par la date d'inscription ;
  le dashboard compare donc tout le monde en base 100 depuis mon inscription.

## 7. Le dashboard

| Question de décision | Graphique | Pourquoi |
|---|---|---|
| Que faire maintenant ? | Trois cartes avec ordre et raison | Lecture immédiate |
| Le modèle est-il encore crédible ? | Prix observé et modèle, par produit | L'écart se voit ; échelles séparées |
| Fais-je mieux que les références ? | Courbes en base 100 | Même point de départ |
| À quel risque ? | Drawdown et volatilité | Distingue gain régulier et gain agité |
| Qu'ai-je décidé et pourquoi ? | Tableau journal | Texte exact, vérifiable |

## 8. Rôle de l'humain

L'automatisation exécute, mais les choix restent les miens : modèle, seuils,
horizon, réserve. Je dois arrêter le workflow et décider à la main si le prix
s'écarte durablement du modèle ou si le R² chute.

## 9. Résultats réels

*À compléter après inscription et plusieurs ticks : rendement, drawdown, écart
aux références, et épisodes notables du journal.*
