"""Backtest "walk-forward" : a chaque tick, un signal ne voit que le passe.

Je compare ma regression saisonniere aux techniques citees dans le manuel et aux
trois traders de reference. J'ecris docs/data/backtest.json (lu par le dashboard).
Limite : mon influence sur le prix du marche n'est pas simulee.
"""
import json, random, time

import numpy as np

import algorithm as algo

WARMUP = 60   # tous les signaux commencent au meme tick, a armes egales
BASELINE_RUNS = 200


def moving_average(prices, n=12):
    return float(np.clip((prices[-1] / np.mean(prices[-n:]) - 1) / 0.04, -1, 1))


def mean_reversion(prices, n=12):
    return -moving_average(prices, n)


def bollinger(prices, n=20, k=1.5):
    window = prices[-n:]
    mean, std = np.mean(window), np.std(window)
    if std == 0:
        return 0.0
    z = (prices[-1] - mean) / std
    return float(-np.sign(z)) if abs(z) > k else 0.0


def momentum(prices, n=5):
    return float(np.clip((prices[-1] / prices[-1 - n] - 1) / 0.04, -1, 1))


def exp_smoothing(prices, alpha=0.3, beta=0.2):
    """Holt : niveau + pente lisses, puis on suit la pente."""
    level, slope = prices[0], 0.0
    for x in prices[1:]:
        previous = level
        level = alpha * x + (1 - alpha) * (level + slope)
        slope = beta * (level - previous) + (1 - beta) * slope
    return float(np.clip(4 * slope / prices[-1] / 0.04, -1, 1))


STRATEGIES = {
    "saisonnier": algo.compute_signal,
    "moyenne_mobile": moving_average,
    "retour_moyenne": mean_reversion,
    "bollinger": bollinger,
    "momentum": momentum,
    "lissage_exp": exp_smoothing,
    "conserver": lambda prices: 0.0,
}
BASELINES = {
    "random_trader": (-1, 1),
    "random_buyer": (0, 1),
    "random_seller": (-1, 0),
}


def simulate(history, products, signals):
    """signals[i][p] = ordre decide avant le tick WARMUP+i, execute a son prix."""
    first = history[WARMUP - 1]
    money, stock = 1000.0, {p: 1000.0 for p in products}
    values = [money + sum(stock[p] * first[p] for p in products)]
    for order, row in zip(signals, history[WARMUP:]):
        for p in products:
            d, price = order[p], row[p]
            if d > 0:
                units = min(100 * d, money / price)
                money -= units * price
                stock[p] += units
            elif d < 0:
                units = min(-100 * d, stock[p])
                money += units * price
                stock[p] -= units
        values.append(money + sum(stock[p] * row[p] for p in products))
    return np.array(values)


def metrics(values):
    returns = np.diff(values) / values[:-1]
    drawdown = values / np.maximum.accumulate(values) - 1
    return {
        "final_value": round(float(values[-1]), 1),
        "total_return": round(float(values[-1] / values[0] - 1), 4),
        "volatility": round(float(returns.std()), 5),
        "max_drawdown": round(float(drawdown.min()), 4),
        "return_per_risk": round(float(returns.mean() / returns.std()), 3)
        if returns.std() else 0.0,
    }


def strategy_orders(history, products, signal, delay=0):
    """delay > 0 simule un workflow en retard : la decision utilisee est ancienne."""
    orders = []
    for end in range(WARMUP, len(history)):
        past = history[: max(end - delay, 1)]
        orders.append({p: signal([r[p] for r in past]) for p in products})
    return orders


def main():
    market = algo.fetch_json(algo.MARKET_URL)
    history, products = market["history"], market["products"]
    results = {}
    for name, signal in STRATEGIES.items():
        values = simulate(history, products, strategy_orders(history, products, signal))
        results[name] = {"values": values, **metrics(values)}

    for name, (low, high) in BASELINES.items():
        runs = []
        for seed in range(BASELINE_RUNS):
            rng = random.Random(seed)
            orders = [{p: rng.uniform(low, high) for p in products}
                      for _ in history[WARMUP:]]
            runs.append(simulate(history, products, orders))
        runs = np.array(runs)
        per_run = [metrics(v) for v in runs]
        results[name] = {"values": runs.mean(axis=0), **{
            k: round(float(np.mean([m[k] for m in per_run])), 5) for k in per_run[0]}}

    late = metrics(simulate(history, products, strategy_orders(
        history, products, algo.compute_signal, delay=1)))

    # Sensibilite : le resultat depend-il d'un reglage tres precis ?
    sensitivity = []
    for name, tested in [("HORIZON_FRACTION", [0.125, 0.25, 0.375]),
                         ("FULL_SIGNAL_RETURN", [0.02, 0.04, 0.08]),
                         ("DEAD_BAND", [0.0, 0.005, 0.02])]:
        original = getattr(algo, name)
        for v in tested:
            setattr(algo, name, v)
            m = metrics(simulate(history, products, strategy_orders(
                history, products, algo.compute_signal)))
            sensitivity.append({"parameter": name, "value": v, **m})
        setattr(algo, name, original)

    ticks = [history[WARMUP - 1]["t"]] + [r["t"] for r in history[WARMUP:]]
    out = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ticks": ticks,
        "strategies": {n: {**r, "values": [round(float(v), 1) for v in r["values"]]}
                       for n, r in results.items()},
        "late_by_one_tick": late,
        "sensitivity": sensitivity,
    }
    with open("docs/data/backtest.json", "w", encoding="utf-8") as f:
        json.dump(out, f)

    print(f"{'strategie':16}{'valeur':>10}{'rendement':>11}{'volat.':>9}{'pire chute':>12}{'rdt/risque':>12}")
    for n, r in sorted(results.items(), key=lambda kv: -kv[1]["final_value"]):
        print(f"{n:16}{r['final_value']:>10.0f}{r['total_return']:>11.1%}"
              f"{r['volatility']:>9.2%}{r['max_drawdown']:>12.1%}{r['return_per_risk']:>12.3f}")
    print("saisonnier avec 1 tick de retard :", late)
    for s in sensitivity:
        print(f"  {s['parameter']}={s['value']}: valeur {s['final_value']:.0f}, "
              f"pire chute {s['max_drawdown']:.1%}, rdt/risque {s['return_per_risk']}")


if __name__ == "__main__":
    main()
