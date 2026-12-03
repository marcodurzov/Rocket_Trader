"""Minimum detectable effect (annualized information ratio / Sharpe of excess returns).
One-sided test, normal approximation: IR_min = (z_{1-alpha} + z_{power}) / sqrt(years)."""
from statistics import NormalDist
N = NormalDist()
def ir_min(years, alpha=0.05, power=0.80, family=1):
    a = alpha / family  # Bonferroni bound for the smallest Holm step
    return (N.inv_cdf(1 - a) + N.inv_cdf(power)) / years ** 0.5
def years_needed(ir, alpha=0.05, power=0.80, family=1):
    a = alpha / family
    return ((N.inv_cdf(1 - a) + N.inv_cdf(power)) / ir) ** 2
rows = [("T05/T06 full 10y, single test", 10, 1), ("Holdout 2y, single test", 2, 1),
        ("Holdout 2y, Holm family 5", 2, 5), ("Holdout 2y, Holm family 9", 2, 9),
        ("Full 10y, Holm family 5", 10, 5), ("v0.5 family 97, 2y holdout", 2, 97),
        ("2005-2026 combined 20y, single", 20, 1)]
for name, y, f in rows:
    print(f"{name:34s} IR_min={ir_min(y, family=f):.2f}")
for ir in (0.3, 0.5, 1.0):
    print(f"years for IR {ir}: single {years_needed(ir):.0f}, family5 {years_needed(ir, family=5):.0f}")
