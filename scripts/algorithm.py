"""ENSIM Trade Center -- calcule decision.json a partir de l'historique des prix.

Le squelette (fetch_json, apply_budget_guard, boucle sur les produits) est celui
du manuel. compute_signal est mon travail : une regression saisonniere
(tendance lineaire + un cycle sinusoidal) re-ajustee a chaque execution.
"""
import json, os, time

import numpy as np
import requests

# Mettre ici l'identifiant donne par l'organisateur (dossier traders/<id>/).
# Tant qu'il est vide, on simule le portefeuille de depart (1000 + 1000 de chaque).
TRADER_ID = "baha_affes"

BASE_URL = "https://raw.githubusercontent.com/exofri/ensim-trade-center/refs/heads/main"
MARKET_URL = f"{BASE_URL}/docs/data/market.json"
LEADERBOARD_URL = f"{BASE_URL}/docs/data/leaderboard.json"
HOLDINGS_URL = f"{BASE_URL}/traders/{TRADER_ID}/holdings.json" if TRADER_ID else ""

MIN_MONEY_RESERVE = 50  # never let a buy signal spend below this much money

# --- Parametres du signal (a savoir justifier dans le rapport) ---
MIN_HISTORY = 40          # en dessous : pas assez de donnees, je ne fais rien
MIN_CYCLES = 1.5          # je n'accepte un cycle que si je l'ai observe 1,5 fois
PERIODS = np.arange(8.0, 200.5, 0.5)  # periodes candidates, en ticks
MIN_R2 = 0.80             # modele trop mauvais -> je ne trade pas
HORIZON_FRACTION = 0.25   # horizon de prevision = un quart de cycle
FULL_SIGNAL_RETURN = 0.04  # variation prevue qui donne un signal de +/-1
DEAD_BAND = 0.005         # variation prevue < 0,5 % : du bruit, je conserve

DECISION_PATH = "decision.json"
LOG_PATH = "docs/data/decision_log.json"
SIGNAL_PATH = "docs/data/signal.json"


def fetch_json(url):
    resp = requests.get(url, proxies={"http": None, "https": None}, timeout=(10, 20))
    resp.raise_for_status()
    return resp.json()


def design_matrix(t, period):
    """Colonnes de (a + b*t) + (c + d*t)*sin + (e + f*t)*cos."""
    w = 2 * np.pi * t / period
    s, c = np.sin(w), np.cos(w)
    return np.column_stack([np.ones_like(t), t, s, t * s, c, t * c])


def fit_season(prices):
    """Moindres carres pour chaque periode candidate ; je garde la meilleure."""
    y = np.asarray(prices, dtype=float)
    n = len(y)
    if n < MIN_HISTORY:
        return None
    t = np.arange(n, dtype=float)
    total = np.sum((y - y.mean()) ** 2)
    if total == 0:
        return None
    best = None
    for period in PERIODS[PERIODS <= n / MIN_CYCLES]:
        X = design_matrix(t, period)
        coef = np.linalg.lstsq(X, y, rcond=None)[0]
        sse = np.sum((y - X @ coef) ** 2)
        if best is None or sse < best["sse"]:
            best = {"period": float(period), "coef": coef, "sse": sse}
    if best is None:
        return None
    best["r2"] = float(1 - best["sse"] / total)
    return best


def analyse(prices):
    """Retourne le signal et tout ce qui permet de l'expliquer (dashboard, log)."""
    info = {"signal": 0.0, "period": None, "r2": None, "horizon": None,
            "expected_return": None, "reason": ""}
    model = fit_season(prices)
    if model is None:
        info["reason"] = f"historique insuffisant ({len(prices)} ticks) : je conserve"
        return info
    period = model["period"]
    horizon = max(2, int(round(period * HORIZON_FRACTION)))
    info.update(period=period, r2=round(model["r2"], 3), horizon=horizon)
    if model["r2"] < MIN_R2:
        info["reason"] = f"modele peu fiable (R2={model['r2']:.2f}) : je conserve"
        return info

    # L'ordre sera execute au prix du PROCHAIN tick (n), pas au dernier prix vu :
    # je compare donc la moyenne prevue apres ce tick au prix prevu a l'execution.
    n = len(prices)
    t_future = np.arange(n, n + horizon + 1, dtype=float)
    forecast = design_matrix(t_future, period) @ model["coef"]
    if forecast[0] <= 0:
        info["reason"] = "prevision non positive : je conserve"
        return info
    expected = float(forecast[1:].mean() / forecast[0] - 1)
    info["expected_return"] = round(expected, 4)
    if abs(expected) < DEAD_BAND:
        info["reason"] = f"variation prevue {expected:+.1%} dans le bruit : je conserve"
        return info
    signal = float(np.clip(expected / FULL_SIGNAL_RETURN, -1, 1))
    info["signal"] = round(signal, 3)
    verb = "achat" if signal > 0 else "vente"
    info["reason"] = (f"{verb} : {expected:+.1%} prevu sur {horizon} ticks "
                      f"(cycle {period:g}, R2={model['r2']:.2f})")
    return info


def compute_signal(prices, held=None):
    """Float dans [-1, 1] : >0 acheter, <0 vendre, 0 conserver.

    held (optionnel) : quantite detenue. Vendre ce que je n'ai pas est une action
    infaisable, je l'exclus avant meme de la comparer aux autres.
    """
    signal = analyse(prices)["signal"]
    if held is not None and signal < 0:
        signal = max(signal, -held / 100)
    return round(float(signal), 3)


def apply_budget_guard(raw_signal, money, price, reserve=MIN_MONEY_RESERVE):
    # A buy signal (positive) that would spend into the reserve gets scaled down,
    # not silently zeroed out -- you still act on the signal, just smaller. A sell
    # signal is never touched here: selling only ever adds money, never risks it.
    if raw_signal <= 0:
        return raw_signal
    if money <= reserve:
        return 0.0
    max_affordable_units = (money - reserve) / price
    desired_units = 100 * raw_signal
    if desired_units <= max_affordable_units:
        return raw_signal
    return round(max_affordable_units / 100, 3)


def update_log(entry):
    """Une ligne par tick de marche : la derniere decision prise remplace la precedente."""
    log = []
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, encoding="utf-8") as f:
            log = json.load(f)
    log = [row for row in log if row["t"] != entry["t"]] + [entry]
    log.sort(key=lambda row: row["t"])
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=1, ensure_ascii=False)


def write_signal_file(history, products, details, updated_at, window=150):
    """Courbe du modele et prevision, pour montrer le signal sur le dashboard."""
    out = {"updated_at": updated_at, "trader_id": TRADER_ID, "products": {}}
    for p in products:
        prices = [row[p] for row in history]
        model = fit_season(prices)
        entry = dict(details[p])
        if model:
            n, horizon = len(prices), entry["horizon"]
            t = np.arange(max(0, n - window), n + horizon + 1, dtype=float)
            curve = design_matrix(t, model["period"]) @ model["coef"]
            entry["model"] = [{"t": history[0]["t"] + int(i), "price": round(float(v), 4)}
                              for i, v in zip(t, curve)]
        out["products"][p] = entry
    os.makedirs(os.path.dirname(SIGNAL_PATH), exist_ok=True)
    with open(SIGNAL_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)


def main():
    market = fetch_json(MARKET_URL)
    products = market["products"]
    history = market["history"]
    if HOLDINGS_URL:
        holdings = fetch_json(HOLDINGS_URL)
    else:
        print("TRADER_ID vide : portefeuille de depart simule (pas encore inscrit).")
        holdings = {"money": 1000.0, "products": {p: 1000.0 for p in products}}

    decision, details = {}, {}
    money = holdings["money"]
    for p in products:
        prices = [row[p] for row in history]
        info = analyse(prices)
        raw = compute_signal(prices, held=holdings["products"].get(p, 0))
        current_price = prices[-1] if prices else 0
        decision[p] = round(apply_budget_guard(raw, money, current_price), 3)
        if decision[p] != info["signal"]:
            info["reason"] += f" | limite par le portefeuille a {decision[p]:+g}"
        details[p] = info
        # L'argent est partage : ce que je prevois de depenser sur ce produit n'est
        # plus disponible pour les suivants (le marche execute A, puis B, puis C).
        money -= 100 * decision[p] * current_price

    decision["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(DECISION_PATH, "w") as f:
        json.dump(decision, f, indent=2)
    print(f"Wrote decision.json: {decision}")
    for p in products:
        print(f"  {p}: {details[p]['reason']}")

    write_signal_file(history, products, details, decision["updated_at"])

    # --- Journal des decisions et KPI (alimente le dashboard) ---
    baselines = {}
    try:
        board = fetch_json(LEADERBOARD_URL)["leaderboard"]
        baselines = {r["id"]: r["total_value"] for r in board if r["baseline"]}
    except Exception as e:  # le journal ne doit jamais bloquer la decision
        print(f"Leaderboard indisponible : {e}")
    if history:
        last = history[-1]
        value = holdings["money"] + sum(holdings["products"][p] * last[p] for p in products)
        update_log({
            "t": last["t"], "market_time": last["timestamp"],
            "decided_at": decision["updated_at"],
            "registered": bool(HOLDINGS_URL),
            "prices": {p: last[p] for p in products},
            "money": round(holdings["money"], 2),
            "holdings": {p: round(holdings["products"][p], 2) for p in products},
            "total_value": round(value, 2),
            "baselines": baselines,
            "decision": {p: decision[p] for p in products},
            "details": details,
        })


if __name__ == "__main__":
    main()
