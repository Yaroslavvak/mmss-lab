"""Зведена таблиця варіантів розміщення і домінування за Парето.
Запуск з кореня репозиторію: python ai/summary.py
Вхід: results/inference.csv, results/accuracy.csv
Вихід: results/placement.csv і таблиця Markdown для звіту
"""
import csv
import statistics
from collections import defaultdict

# Квантиль t-розподілу для 95% інтервалу за кількістю прогонів n
T975 = {
    2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571,
    7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262,
}
HEAD = [
    "Варіант", "A", "Медіана, мс", "p95, мс", "±, мс",
    "Пам'ять, МБ", "Ядер", "Домінує",
]


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def dominates(a, b):
    """a не гірший за b за всіма показниками й кращий хоча б за одним."""
    pa = (-a["acc"], a["p95_ms"], a["mem_mb"], a["cpu"])
    pb = (-b["acc"], b["p95_ms"], b["mem_mb"], b["cpu"])
    return pa != pb and all(x <= y for x, y in zip(pa, pb))


acc = {r["model"]: float(r["acc"]) for r in read("results/accuracy.csv")}
runs = defaultdict(list)
for r in read("results/inference.csv"):
    runs[(r["place"], r["model"])].append(r)

rows = []
for (place, model), rs in runs.items():
    n = len(rs)
    col = {c: [float(r[c]) for r in rs] for c in ("med_ms", "p95_ms", "mem_mb", "cpu")}
    t = T975.get(n, 1.96)  # понад 10 прогонів -> 1.96
    half = t * statistics.stdev(col["p95_ms"]) / n ** 0.5 if n > 1 else 0
    rows.append({
        "variant": f"{place}_{model}",
        "runs": n,
        "acc": acc[model],
        "med_ms": round(statistics.mean(col["med_ms"]), 1),
        "p95_ms": round(statistics.mean(col["p95_ms"]), 1),
        "p95_ci_ms": round(half, 1),  # половина інтервалу
        "mem_mb": round(statistics.median(col["mem_mb"]), 1),
        "cpu": round(statistics.median(col["cpu"]), 2),
    })

for r in rows:
    r["dominated_by"] = " ".join(
        o["variant"] for o in rows if dominates(o, r)
    ) or "-"

with open("results/placement.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

print("| " + " | ".join(HEAD) + " |")
print("|" + "---|" * len(HEAD))
for r in rows:
    cells = [str(v) for k, v in r.items() if k != "runs"]
    print("| " + " | ".join(cells) + " |")