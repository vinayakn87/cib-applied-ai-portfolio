"""Label defaults and splits, then report the bad rate by vintage as a table and a chart.

uv run task p1-target   (after p1-load)

Writes data/processed/target.parquet, results/bad_rate_by_vintage.md and
results/bad_rate_by_vintage.png.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config, Years
from p1_credit_ml.data.profile import md_table
from p1_credit_ml.data.target import build_target
from shared.config import load_typed_config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config = load_typed_config(P1Config, parser.parse_args().config)
paths, split, window = config.paths, config.split, config.target.window_months

if not paths.interim_loans.exists():
    raise SystemExit("No interim data yet: run `uv run task p1-load` first.")
counts = build_target(paths.interim_loans, config, paths.target_loans)

con = duckdb.connect()
con.execute(f"CREATE VIEW target AS SELECT * FROM '{paths.target_loans.as_posix()}'")
rate = "printf('%.2f%%', 100 * avg(is_default))"

# ---- table ---------------------------------------------------------------------------------
reasons = ["kept", "window_incomplete", "cancelled", "undisbursed", "chargeoff_undated"]
excluded = ["| Loans | Count |", "|---|---|"]
excluded += [f"| {r} | {counts.get(r, 0):,} |" for r in reasons]
excluded.append(f"| Total | {sum(counts.values()):,} |")
excluded_table = "\n".join(excluded)

by_year = md_table(
    con,
    f"""
    SELECT ApprovalFY::VARCHAR AS FY, coalesce(any_value(split), 'not used') AS split,
           count(*) AS loans, sum(is_default)::INTEGER AS defaults, {rate} AS "default rate"
    FROM target GROUP BY ApprovalFY ORDER BY ApprovalFY
    """,
)
test_by_month = md_table(
    con,
    f"""
    SELECT strftime(date_trunc('month', ApprovalDate), '%Y-%m') AS "approval month",
           count(*) AS loans, sum(is_default)::INTEGER AS defaults, {rate} AS "default rate"
    FROM target WHERE split = 'test' GROUP BY 1 ORDER BY 1
    """,
)
text = f"""# Bad rate by vintage

Do not edit by hand: written by `uv run task p1-target`.

A loan is a default if it was charged off within {window} months of approval (ADR 0001).
Loan status is as of {config.raw_data.as_of}.

## Loans kept and left out

{excluded_table}

## Default rate by approval fiscal year

{by_year}

## Test year by approval month

The window of the last loans in the test year closes on the as-of date. A drop in the last
months would mean charge-offs are recorded late.

{test_by_month}
"""
paths.bad_rate_table.write_bytes(text.encode())

# ---- chart ---------------------------------------------------------------------------------
rows = con.execute(
    "SELECT ApprovalFY, 100 * avg(is_default) FROM target GROUP BY 1 ORDER BY 1"
).fetchall()
years, rates = [r[0] for r in rows], [r[1] for r in rows]
ink, muted, series = "#191919", "#666666", "#257de0"

fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150)
bands = [
    (Years(first=years[0], last=split.train.first - 1), "Not used", "#f2f2f2"),
    (split.train, "Train", "#e8f1fc"),
    (Years(first=split.train.last + 1, last=split.validation.first - 1), "Not used", "#f2f2f2"),
    (split.validation, "Validation", "#d6e7fb"),
    (split.test, "Test", "#c2dbf8"),
]
top = max(rates) * 1.25
for years_, label, colour in bands:
    ax.axvspan(years_.first - 0.5, years_.last + 0.5, color=colour, zorder=0, lw=0)
    ax.text(
        (years_.first + years_.last) / 2,
        top * 0.97,
        label,
        ha="center",
        va="top",
        fontsize=8,
        color=muted,
        rotation=90 if years_.first == years_.last else 0,  # one-year bands are narrow
    )
ax.plot(years, rates, color=series, lw=2, marker="o", ms=5, zorder=3)
for year in (split.validation.first, split.test.first):
    if year in years:
        value = rates[years.index(year)]
        ax.annotate(
            f"{value:.2f}%",
            (year, value),
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            fontsize=8,
            color=ink,
        )
ax.set_ylim(0, top)
ax.set_xlim(years[0] - 0.5, years[-1] + 0.5)
ax.set_xticks(years[::2])
ax.set_xlabel("Approval fiscal year", color=muted, fontsize=9)
ax.set_ylabel(f"Charged off within {window} months (%)", color=muted, fontsize=9)
ax.set_title("SBA 7(a) default rate by approval year", loc="left", color=ink, fontsize=11)
ax.grid(axis="y", color="#e5e5e5", lw=0.8)
ax.tick_params(colors=muted, labelsize=8, length=0)
for side in ("top", "right", "left"):
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#cccccc")
fig.tight_layout()
fig.savefig(paths.bad_rate_chart)

print(f"p1-target: {counts.get('kept', 0):,} loans kept -> {paths.target_loans}")
print(f"p1-target: -> {paths.bad_rate_table}, {paths.bad_rate_chart}")
