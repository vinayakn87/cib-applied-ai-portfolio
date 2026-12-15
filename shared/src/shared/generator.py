"""Seeded synthetic transaction-banking world shared by p2 and p3.

One fictional bank. Its clients (large corporates, mid-market firms and financial
institutions) hold accounts with it and send and receive payments over an 18-month window.

Bookkeeping model (the clean world; exceptions are injected later by ``inject_exceptions``):

- outbound: debit the client account in its currency, credit the bank's nostro in the
  instructed currency. The correspondent's statement of that nostro shows a debit.
- inbound: the mirror image (debit nostro, credit client; statement shows a credit).
- internal (book transfer): debit one client account, credit another in the same currency.
  No nostro leg, so no statement line.
- cross-currency: two extra legs on the bank's FX position accounts, so every payment
  balances (debits equal credits) within each currency.
- returned: the original legs are booked on the value date and reversed on the return date;
  both appear on the nostro statement.
- rejected and pending payments are never booked: no ledger entries, no statement lines.

Statement lines use the account holder's view (camt.053 style): money arriving in the nostro
is CRDT on the statement, while the bank's own books record that asset increase as DBIT.
Reconciliation therefore matches ledger DBIT to statement CRDT and vice versa.

Fees are assessed per outbound payment and billed monthly (analysis billing), so they are
not ledger entries and do not affect reconciliation.

Run with ``uv run task data``.
"""

from __future__ import annotations

import argparse
import time
from datetime import date
from pathlib import Path
from typing import Literal

import duckdb
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from shared.config import load_typed_config

Segment = Literal["large_corp", "mid_market", "fi"]
Direction = Literal["outbound", "inbound", "internal"]

DIRECTIONS: tuple[Direction, ...] = ("outbound", "inbound", "internal")
BOOKED_STATUSES = ("settled", "returned")
DEBIT, CREDIT = "DBIT", "CRDT"
SEPA_CURRENCY = "EUR"  # EUR to EUR payments use charge bearer SLEV (service level)
_NAT = np.datetime64("NaT", "ns")

DEFAULT_CONFIG = Path("shared/configs/generator.yaml")
DEFAULT_OUTPUT = Path("data/synthetic/bank.duckdb")

# Name parts for fictional company names. Words were picked to avoid well-known firms.
_NAME_WORDS = (
    "Alder",
    "Ashby",
    "Bramwell",
    "Calder",
    "Corran",
    "Dunmore",
    "Elmstead",
    "Fenwick",
    "Glenrock",
    "Halden",
    "Ivel",
    "Kestrel",
    "Larchmont",
    "Marlow",
    "Norland",
    "Oakhurst",
    "Pellam",
    "Quarrin",
    "Rowan",
    "Selby",
    "Thornbury",
    "Upland",
    "Varden",
    "Wexcombe",
    "Yarrow",
    "Zephyr",
    "Brightwater",
    "Coldharbour",
    "Fairhaven",
    "Greystone",
    "Highmoor",
    "Kingsmere",
    "Lowther",
    "Meridale",
    "Redcliff",
    "Silverbeck",
    "Stonebridge",
    "Tidewell",
    "Westerly",
    "Windrush",
    "Ardent",
    "Beckford",
    "Cresswell",
    "Dovecote",
    "Easterby",
    "Foxley",
    "Gilmore",
    "Hawksmoor",
    "Inverell",
    "Juniper",
    "Kelvedon",
    "Lindqvist",
    "Moorcroft",
    "Nettlebed",
    "Orrin",
    "Pemberly",
    "Quenby",
    "Ravensworth",
    "Saltmarsh",
    "Tamsin",
)
_INDUSTRY_CORES: dict[str, tuple[str, ...]] = {
    "manufacturing": ("Engineering", "Components", "Industries"),
    "energy": ("Energy", "Power", "Renewables"),
    "pharmaceuticals": ("Pharma", "Life Sciences", "Therapeutics"),
    "retail": ("Retail", "Stores", "Brands"),
    "telecoms": ("Telecom", "Networks", "Communications"),
    "logistics": ("Logistics", "Freight", "Shipping"),
    "technology": ("Systems", "Technologies", "Software"),
    "wholesale": ("Trading", "Distribution", "Supplies"),
    "construction": ("Construction", "Builders", "Infrastructure"),
    "professional_services": ("Consulting", "Advisory", "Partners"),
    "healthcare": ("Healthcare", "Medical", "Care"),
    "hospitality": ("Hotels", "Hospitality", "Leisure"),
    "food_and_beverage": ("Foods", "Brewing", "Bakeries"),
    "banking": ("Bank", "Banking Group", "Merchant Bank"),
    "asset_management": ("Asset Management", "Investors", "Capital"),
    "insurance": ("Insurance", "Assurance", "Reinsurance"),
    "broker_dealer": ("Securities", "Markets", "Brokers"),
    "payments": ("Payments", "Pay", "Merchant Services"),
}
_REMITTANCE_PURPOSES = {
    "supplier",
    "intercompany",
    "rent",
    "tax",
    "dividend",
    "payroll",
    "treasury",
    "customer_receipt",
    "refund",
    "sweep",
    "on_us_transfer",
}


# --------------------------------------------------------------------------- config


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CountryConfig(_Strict):
    weight: float = Field(gt=0)
    currency: str
    legal_forms: list[str] = Field(min_length=1)


class SegmentConfig(_Strict):
    share: float = Field(gt=0)
    accounts_weight: float = Field(gt=0)
    activity: float = Field(gt=0)
    amount_median_usd: float = Field(gt=0)
    amount_sigma: float = Field(gt=0)
    fx_spread_bps: float = Field(ge=0)
    fee_usd: float = Field(ge=0)
    industries: list[str] = Field(min_length=1)


class PurposeConfig(_Strict):
    outbound: dict[str, float]
    inbound: dict[str, float]
    payroll_share_at_month_end: float = Field(ge=0, le=1)
    payroll_amount_multiplier: float = Field(gt=0)
    fi_treasury_share: float = Field(ge=0, le=1)


class StandingInstructionConfig(_Strict):
    share: float = Field(ge=0, le=1)
    values: dict[str, float]


class FxPairConfig(_Strict):
    start: float = Field(gt=0)
    daily_vol: float = Field(gt=0)


class SeasonalityConfig(_Strict):
    weekday_weights: list[float] = Field(min_length=5, max_length=5)
    month_end_business_days: int = Field(ge=0)
    month_end_multiplier: float = Field(gt=0)
    month_start_multiplier: float = Field(gt=0)
    annual_growth: float


class StatusConfig(_Strict):
    rejected_share: float = Field(ge=0, lt=1)
    returned_share: float = Field(ge=0, lt=1)
    pending_window_business_days: int = Field(ge=0)
    pending_share_in_window: float = Field(ge=0, le=1)
    return_lag_business_days: tuple[int, int]
    reject_reasons: dict[str, float]
    return_reasons: dict[str, float]


class GeneratorConfig(_Strict):
    seed: int
    start_date: date
    months: int = Field(ge=3)
    n_clients: int = Field(gt=0)
    n_accounts: int = Field(gt=0)
    n_payments: int = Field(gt=0)
    n_external_counterparties: int = Field(gt=0)
    counterparty_concentration: float = Field(ge=0)
    counterparty_fi_share: float = Field(ge=0, le=1)
    currency_weights: dict[str, float]
    zero_decimal_currencies: list[str]
    home_currency_share: float = Field(ge=0, le=1)
    countries: dict[str, CountryConfig]
    segments: dict[Segment, SegmentConfig]
    client_tenure_days: tuple[int, int]
    onboard_in_window_share: float = Field(ge=0, le=1)
    min_account_history_days: int = Field(gt=0)
    account_types: dict[str, float]
    payable_account_types: list[str]
    account_activity_sigma: float = Field(ge=0)
    direction_mix: dict[Direction, float]
    internal_same_client_share: float = Field(ge=0, le=1)
    cross_currency_share: float = Field(ge=0, le=1)
    amount_bounds_usd: tuple[float, float]
    purposes: PurposeConfig
    charge_bearer_mix: dict[str, float]
    charge_bearer_follows_instruction: float = Field(ge=0, le=1)
    fee_cross_currency_multiplier: float = Field(gt=0)
    standing_instructions: dict[str, StandingInstructionConfig]
    fx_pairs: dict[str, FxPairConfig]
    seasonality: SeasonalityConfig
    status: StatusConfig

    @property
    def currencies(self) -> list[str]:
        return list(self.currency_weights)

    @model_validator(mode="after")
    def _consistent(self) -> GeneratorConfig:
        problems: list[str] = []
        start = pd.Timestamp(self.start_date)
        window_days = (start + pd.DateOffset(months=self.months) - start).days
        if window_days <= 2 * self.min_account_history_days:
            problems.append("window must be longer than 2 * min_account_history_days")
        if self.n_accounts < self.n_clients:
            problems.append("n_accounts must be >= n_clients (every client has an account)")
        if "USD" not in self.currencies:
            problems.append("USD must be in currencies (FX rates are quoted against USD)")
        quoted = {p[:3] for p in self.fx_pairs} | {p[3:] for p in self.fx_pairs}
        if missing := set(self.currencies) - quoted - {"USD"}:
            problems.append(f"no FX pair for {sorted(missing)}")
        if bad := {c.currency for c in self.countries.values()} - set(self.currencies):
            problems.append(f"country currencies not in currencies: {sorted(bad)}")
        if bad := set(self.payable_account_types) - set(self.account_types):
            problems.append(f"payable_account_types not in account_types: {sorted(bad)}")
        if "current" not in self.account_types:
            problems.append("account_types must include 'current' (every client's first account)")
        industries = {i for s in self.segments.values() for i in s.industries}
        if bad := industries - set(_INDUSTRY_CORES):
            problems.append(f"unknown industries: {sorted(bad)}")
        purposes = set(self.purposes.outbound) | set(self.purposes.inbound)
        if bad := purposes - _REMITTANCE_PURPOSES:
            problems.append(f"unknown purposes: {sorted(bad)}")
        if problems:
            raise ValueError("; ".join(problems))
        return self


# ----------------------------------------------------------------------------- build


def build_world(cfg: GeneratorConfig) -> dict[str, pd.DataFrame]:
    """Generate every table in memory. Same config and seed give identical output."""
    # One independent random stream per table, so changing how one table is generated
    # does not shift the random numbers (and therefore the data) of the others.
    streams = ("clients", "accounts", "fx", "instructions", "counterparties", "payments", "fees")
    seeds = np.random.SeedSequence(cfg.seed).spawn(len(streams))
    rng = {name: np.random.default_rng(s) for name, s in zip(streams, seeds, strict=True)}

    bdays = business_days(cfg)
    clients = _make_clients(cfg, rng["clients"], bdays)
    accounts = _make_accounts(cfg, rng["accounts"], clients, bdays)
    fx_rates, usd_per = _make_fx_rates(cfg, rng["fx"], bdays)
    instructions = _make_standing_instructions(cfg, rng["instructions"], clients)
    counterparties = _make_counterparties(cfg, rng["counterparties"], set(clients["name"]))
    payments = _make_payments(
        cfg, rng["payments"], clients, accounts, counterparties, bdays, usd_per
    )
    fees = _make_fees(cfg, rng["fees"], payments, instructions, usd_per)
    ledger = _make_ledger(payments)
    statements = _make_statements(ledger, payments)

    return {
        "clients": clients,
        "accounts": accounts,
        "fx_rates": fx_rates,
        "payments": payments.drop(columns=[c for c in payments if c.startswith("_")]),
        "ledger_entries": ledger,
        "counterparty_statements": statements,
        "standing_instructions": instructions,
        "fees": fees,
    }


def business_days(cfg: GeneratorConfig) -> pd.DatetimeIndex:
    start = pd.Timestamp(cfg.start_date)
    end = start + pd.DateOffset(months=cfg.months) - pd.Timedelta(days=1)
    return pd.bdate_range(start, end)


def _normalised(weights: dict[str, float]) -> tuple[list[str], np.ndarray]:
    keys = list(weights)
    p = np.array([weights[k] for k in keys], dtype=float)
    return keys, p / p.sum()


def _company_names(
    rng: np.random.Generator,
    countries: np.ndarray,
    industries: np.ndarray,
    legal_forms: dict[str, list[str]],
    taken: set[str],
) -> list[str]:
    names: list[str] = []
    for country, industry in zip(countries, industries, strict=True):
        for _ in range(100):
            name = " ".join(
                (
                    str(rng.choice(_NAME_WORDS)),
                    str(rng.choice(_INDUSTRY_CORES[industry])),
                    str(rng.choice(legal_forms[country])),
                )
            )
            if name not in taken:
                break
        else:
            raise RuntimeError("Ran out of unique company names; add words to _NAME_WORDS")
        taken.add(name)
        names.append(name)
    return names


def _make_clients(
    cfg: GeneratorConfig, rng: np.random.Generator, bdays: pd.DatetimeIndex
) -> pd.DataFrame:
    n = cfg.n_clients
    seg_keys, seg_p = _normalised({k: v.share for k, v in cfg.segments.items()})
    ctry_keys, ctry_p = _normalised({k: v.weight for k, v in cfg.countries.items()})
    segment = rng.choice(seg_keys, size=n, p=seg_p)
    country = rng.choice(ctry_keys, size=n, p=ctry_p)
    industry = np.array([rng.choice(cfg.segments[s].industries) for s in segment])

    start, end = bdays[0], bdays[-1]
    latest_in_window = (end - start).days - 2 * cfg.min_account_history_days
    in_window = rng.random(n) < cfg.onboard_in_window_share
    offset_days = np.where(
        in_window,
        rng.integers(0, latest_in_window, n),
        -rng.integers(*cfg.client_tenure_days, n),
    )
    onboard = start + pd.to_timedelta(offset_days, unit="D")

    legal_forms = {k: v.legal_forms for k, v in cfg.countries.items()}
    return pd.DataFrame(
        {
            "client_id": [f"CL{i:06d}" for i in range(1, n + 1)],
            "name": _company_names(rng, country, industry, legal_forms, set()),
            "segment": segment,
            "country": country,
            "industry": industry,
            "onboard_date": onboard,
        }
    )


def nostro_account(currency: str) -> str:
    """The bank's nostro account at its correspondent for ``currency``."""
    return f"NOSTRO-{currency}"


def fx_position_account(currency: str) -> str:
    """The bank's FX position account for ``currency``."""
    return f"FXPOS-{currency}"


def _make_accounts(
    cfg: GeneratorConfig, rng: np.random.Generator, clients: pd.DataFrame, bdays: pd.DatetimeIndex
) -> pd.DataFrame:
    weights = clients["segment"].map(lambda s: cfg.segments[s].accounts_weight).to_numpy()
    extra = rng.multinomial(cfg.n_accounts - len(clients), weights / weights.sum())
    owner = np.repeat(np.arange(len(clients)), 1 + extra)
    n = len(owner)
    is_first = np.r_[True, owner[1:] != owner[:-1]]

    home = clients["country"].map(lambda c: cfg.countries[c].currency).to_numpy()[owner]
    ccy_keys, ccy_p = _normalised(cfg.currency_weights)
    currency = np.where(
        rng.random(n) < cfg.home_currency_share, home, rng.choice(ccy_keys, size=n, p=ccy_p)
    )
    type_keys, type_p = _normalised(cfg.account_types)
    account_type = np.where(is_first, "current", rng.choice(type_keys, size=n, p=type_p))

    onboard = clients["onboard_date"].to_numpy()[owner]
    latest = (bdays[-1] - pd.Timedelta(days=cfg.min_account_history_days)).to_datetime64()
    span = (latest - onboard).astype("timedelta64[D]").astype(int)
    later = onboard + pd.to_timedelta(rng.random(n) * span, unit="D").floor("D").to_numpy()
    open_date = np.where(is_first, onboard, later)

    client_accounts = pd.DataFrame(
        {
            "account_id": [f"AC{i:08d}" for i in range(1, n + 1)],
            "client_id": clients["client_id"].to_numpy()[owner],
            "currency": currency,
            "account_type": account_type,
            "open_date": pd.to_datetime(open_date),
        }
    )
    bank_open = clients["onboard_date"].min()
    bank_accounts = pd.DataFrame(
        [
            (make(c), None, c, kind, bank_open)
            for kind, make in (("nostro", nostro_account), ("fx_position", fx_position_account))
            for c in cfg.currencies
        ],
        columns=client_accounts.columns,
    )
    return pd.concat([client_accounts, bank_accounts], ignore_index=True)


def _make_fx_rates(
    cfg: GeneratorConfig, rng: np.random.Generator, bdays: pd.DatetimeIndex
) -> tuple[pd.DataFrame, np.ndarray]:
    """Daily rates per pair (market quoting convention) plus a USD-per-unit matrix.

    ``usd_per[i, d]`` is the USD value of one unit of ``cfg.currencies[i]`` on business day
    ``d``, derived from the rounded stored rates so anyone can reproduce conversions from
    the fx_rates table alone.
    """
    n_days = len(bdays)
    usd_per = np.ones((len(cfg.currencies), n_days))
    index = {c: i for i, c in enumerate(cfg.currencies)}
    frames = []
    for pair, spec in cfg.fx_pairs.items():
        shocks = rng.normal(0.0, spec.daily_vol, n_days)
        shocks[0] = 0.0
        path = np.round(spec.start * np.exp(np.cumsum(shocks)), 6)
        base, quote = pair[:3], pair[3:]
        if quote == "USD":
            usd_per[index[base]] = path
        elif base == "USD":
            usd_per[index[quote]] = 1.0 / path
        else:
            raise ValueError(f"FX pair {pair} must have USD on one side")
        frames.append(pd.DataFrame({"date": bdays, "ccy_pair": pair, "rate": path}))
    return pd.concat(frames, ignore_index=True), usd_per


def _make_standing_instructions(
    cfg: GeneratorConfig, rng: np.random.Generator, clients: pd.DataFrame
) -> pd.DataFrame:
    frames = []
    for rule_type, rule in cfg.standing_instructions.items():
        has_rule = rng.random(len(clients)) < rule.share
        keys, p = _normalised(rule.values)
        frames.append(
            pd.DataFrame(
                {
                    "client_id": clients["client_id"].to_numpy()[has_rule],
                    "rule_type": rule_type,
                    "rule_value": rng.choice(keys, size=int(has_rule.sum()), p=p),
                }
            )
        )
    return pd.concat(frames, ignore_index=True).sort_values(["client_id", "rule_type"])


def _make_counterparties(
    cfg: GeneratorConfig, rng: np.random.Generator, taken: set[str]
) -> pd.DataFrame:
    """External parties our clients pay and get paid by. Not a table: they appear only as
    account IDs and names on payments. Financial institutions among them take the treasury
    flows; corporates take everything else."""
    n = cfg.n_external_counterparties
    ctry_keys, ctry_p = _normalised({k: v.weight for k, v in cfg.countries.items()})
    country = rng.choice(ctry_keys, size=n, p=ctry_p)
    is_fi = rng.random(n) < cfg.counterparty_fi_share
    fi_industries = sorted(cfg.segments["fi"].industries)
    corporate = sorted({i for k, s in cfg.segments.items() if k != "fi" for i in s.industries})
    industry = np.where(is_fi, rng.choice(fi_industries, size=n), rng.choice(corporate, size=n))
    legal_forms = {k: v.legal_forms for k, v in cfg.countries.items()}
    rank = rng.permutation(n) + 1
    return pd.DataFrame(
        {
            "account_id": [f"EXT-{c}-{i:07d}" for i, c in enumerate(country, start=1)],
            "name": _company_names(rng, country, industry, legal_forms, set(taken)),
            "currency": [cfg.countries[c].currency for c in country],
            "is_fi": is_fi,
            "weight": 1.0 / rank**cfg.counterparty_concentration,
        }
    )


def _calendar_flags(bdays: pd.DatetimeIndex, month_end_days: int) -> tuple[np.ndarray, ...]:
    month = pd.Series(bdays.to_period("M"))
    month_start = month.groupby(month).cumcount().to_numpy() == 0
    month_end = month.groupby(month).cumcount(ascending=False).to_numpy() < month_end_days
    return month_start, month_end


def _day_weights(cfg: GeneratorConfig, bdays: pd.DatetimeIndex) -> np.ndarray:
    s = cfg.seasonality
    month_start, month_end = _calendar_flags(bdays, s.month_end_business_days)
    years = (bdays - bdays[0]).days.to_numpy() / 365.25
    return (
        np.asarray(s.weekday_weights)[bdays.day_of_week]
        * np.where(month_end, s.month_end_multiplier, 1.0)
        * np.where(month_start, s.month_start_multiplier, 1.0)
        * (1.0 + s.annual_growth) ** years
    )


def _round_ccy(values: np.ndarray, zero_decimals: np.ndarray) -> np.ndarray:
    return np.where(zero_decimals, np.round(values, 0), np.round(values, 2))


def _make_payments(
    cfg: GeneratorConfig,
    rng: np.random.Generator,
    clients: pd.DataFrame,
    accounts: pd.DataFrame,
    counterparties: pd.DataFrame,
    bdays: pd.DatetimeIndex,
    usd_per: np.ndarray,
) -> pd.DataFrame:
    n, n_days = cfg.n_payments, len(bdays)
    client_info = clients.set_index("client_id")
    client_accts = accounts[accounts["client_id"].notna()].reset_index(drop=True)
    payable = client_accts[client_accts["account_type"].isin(cfg.payable_account_types)]
    payable = payable.reset_index(drop=True)

    # Each account has a heavy-tailed activity rate per business day while it is open.
    # Sample the day first (seasonality x total activity of accounts open that day), then an
    # account among those already open, in proportion to its activity. This keeps a
    # recently opened account from crowding its share of payments into its few open months.
    acct_segment = payable["client_id"].map(client_info["segment"]).to_numpy()
    activity = np.array([cfg.segments[s].activity for s in acct_segment])
    activity = activity * rng.lognormal(0.0, cfg.account_activity_sigma, len(payable))
    by_open = np.argsort(payable["open_date"].to_numpy(), kind="stable")
    cum_activity = np.cumsum(activity[by_open])
    n_open = np.searchsorted(payable["open_date"].to_numpy()[by_open], bdays.to_numpy(), "right")
    open_activity = np.where(n_open > 0, cum_activity[np.maximum(n_open - 1, 0)], 0.0)
    day_p = _day_weights(cfg, bdays) * open_activity
    day = rng.choice(n_days, size=n, p=day_p / day_p.sum())
    u = rng.random(n) * open_activity[day]
    pick = by_open[np.searchsorted(cum_activity, u, side="right")]
    value_date = bdays.to_numpy()[day]
    acct_id = payable["account_id"].to_numpy()[pick]
    acct_ccy = payable["currency"].to_numpy()[pick]
    client_id = payable["client_id"].to_numpy()[pick]
    segment = acct_segment[pick]

    dir_keys, dir_p = _normalised(dict(cfg.direction_mix))
    direction = rng.choice(dir_keys, size=n, p=dir_p).astype(object)
    purpose = np.empty(n, dtype=object)

    # Internal transfers: the creditor is another client account in the same currency.
    all_ids = client_accts["account_id"].to_numpy()
    all_client = client_accts["client_id"].to_numpy()
    all_open = client_accts["open_date"].to_numpy()
    all_ccy = client_accts["currency"].to_numpy()
    by_ccy = {c: np.flatnonzero(all_ccy == c) for c in cfg.currencies}
    by_client_ccy = client_accts.groupby(["client_id", "currency"]).indices
    internal_creditor = np.full(n, -1)

    def usable(candidates: np.ndarray, i: int) -> np.ndarray:
        """Candidate creditor accounts: not the debtor, and already open on the value date."""
        ok = (all_ids[candidates] != acct_id[i]) & (all_open[candidates] <= value_date[i])
        return candidates[ok]

    no_accounts = np.array([], dtype=int)
    for i in np.flatnonzero(direction == "internal"):
        own = usable(by_client_ccy.get((client_id[i], acct_ccy[i]), no_accounts), i)
        if len(own) and rng.random() < cfg.internal_same_client_share:
            internal_creditor[i], purpose[i] = rng.choice(own), "sweep"
            continue
        others = usable(by_ccy[acct_ccy[i]], i)
        if len(others):
            internal_creditor[i], purpose[i] = rng.choice(others), "on_us_transfer"
        else:
            direction[i] = "outbound"  # nobody to transfer to; becomes an external payment
    out, inn, internal = (direction == d for d in DIRECTIONS)

    # Purposes for external payments, with payroll at month end and FI treasury flows.
    for mask, mix in ((out, cfg.purposes.outbound), (inn, cfg.purposes.inbound)):
        keys, p = _normalised(mix)
        purpose[mask] = rng.choice(keys, size=int(mask.sum()), p=p)
    _, month_end = _calendar_flags(bdays, cfg.seasonality.month_end_business_days)
    payroll = (
        out
        & (segment != "fi")
        & month_end[day]
        & (rng.random(n) < cfg.purposes.payroll_share_at_month_end)
    )
    purpose[payroll] = "payroll"
    treasury = (segment == "fi") & ~internal & (rng.random(n) < cfg.purposes.fi_treasury_share)
    purpose[treasury] = "treasury"

    # Instructed currency: a share of external payments are cross-currency, into another
    # currency drawn by the market-share weights.
    ccys = np.array(cfg.currencies)
    ccy_w = np.array([cfg.currency_weights[c] for c in ccys])
    acct_ci = pd.Series(acct_ccy).map({c: i for i, c in enumerate(ccys)}).to_numpy()
    cross = ~internal & (rng.random(n) < cfg.cross_currency_share)
    instr_ci = acct_ci.copy()
    for a in range(len(ccys)):
        mask = cross & (acct_ci == a)
        target_w = np.where(np.arange(len(ccys)) == a, 0.0, ccy_w)
        instr_ci[mask] = rng.choice(len(ccys), size=int(mask.sum()), p=target_w / target_w.sum())
    instr_ccy = ccys[instr_ci]

    # Amounts: lognormal in USD by segment, then into the instructed currency at the day's
    # rate; the account side converts at mid plus the segment's FX spread.
    median = np.array([cfg.segments[s].amount_median_usd for s in segment])
    sigma = np.array([cfg.segments[s].amount_sigma for s in segment])
    usd = rng.lognormal(np.log(median), sigma)
    usd = np.clip(
        np.where(payroll, usd * cfg.purposes.payroll_amount_multiplier, usd), *cfg.amount_bounds_usd
    )
    zero_dec = np.isin(ccys, cfg.zero_decimal_currencies)
    rate_i, rate_a = usd_per[instr_ci, day], usd_per[acct_ci, day]
    instructed = _round_ccy(usd / rate_i, zero_dec[instr_ci])
    spread = np.array([cfg.segments[s].fx_spread_bps for s in segment]) / 1e4
    side = np.where(out, 1.0, -1.0)  # outbound: client buys currency; inbound: client sells
    converted = _round_ccy(instructed * rate_i / rate_a * (1 + side * spread), zero_dec[acct_ci])
    amount = np.where(cross, converted, instructed)

    # External counterparties use the instructed currency; treasury flows go to FIs.
    ext_acct = np.empty(n, dtype=object)
    ext_name = np.empty(n, dtype=object)
    is_treasury = purpose == "treasury"
    for c in cfg.currencies:
        in_ccy = counterparties["currency"] == c
        for fi_flow in (True, False):
            mask = ~internal & (instr_ccy == c) & (is_treasury == fi_flow)
            pool = counterparties[in_ccy & (counterparties["is_fi"] == fi_flow)]
            if pool.empty:  # tiny configs may lack one kind of party in a currency
                pool = counterparties[in_ccy]
            w = pool["weight"].to_numpy()
            chosen = rng.choice(len(pool), size=int(mask.sum()), p=w / w.sum())
            ext_acct[mask] = pool["account_id"].to_numpy()[chosen]
            ext_name[mask] = pool["name"].to_numpy()[chosen]
    client_name = client_info["name"]
    our_name = pd.Series(client_id).map(client_name).to_numpy()
    cred_idx = np.maximum(internal_creditor, 0)
    internal_acct = all_ids[cred_idx]
    internal_name = pd.Series(all_client[cred_idx]).map(client_name).to_numpy()

    # Lifecycle status.
    st = cfg.status
    r = rng.random(n)
    lag = rng.integers(st.return_lag_business_days[0], st.return_lag_business_days[1] + 1, n)
    rejected = r < st.rejected_share
    returned = (
        ~rejected & ~internal & (r < st.rejected_share + st.returned_share) & (day + lag < n_days)
    )
    pending = (
        ~rejected
        & ~returned
        & (day >= n_days - st.pending_window_business_days)
        & (rng.random(n) < st.pending_share_in_window)
    )
    status = np.select(
        [rejected, returned, pending], ["rejected", "returned", "pending"], "settled"
    )
    reason = np.full(n, None, dtype=object)
    for mask, mix in ((rejected, st.reject_reasons), (returned, st.return_reasons)):
        keys, p = _normalised(mix)
        reason[mask] = rng.choice(keys, size=int(mask.sum()), p=p)
    booked = np.isin(status, BOOKED_STATUSES)

    payments = pd.DataFrame(
        {
            "direction": direction,
            "debtor_account": np.where(inn, ext_acct, acct_id),
            "debtor_name": np.where(inn, ext_name, our_name),
            "creditor_account": np.where(out, ext_acct, np.where(inn, acct_id, internal_acct)),
            "creditor_name": np.where(out, ext_name, np.where(inn, our_name, internal_name)),
            "amount": amount,
            "currency": acct_ccy,
            "instructed_amount": instructed,
            "instructed_currency": instr_ccy,
            "value_date": pd.to_datetime(value_date),
            "booking_date": pd.to_datetime(np.where(booked, value_date, _NAT)),
            "status": status,
            "status_reason": reason,
            "return_date": pd.to_datetime(
                np.where(returned, bdays.to_numpy()[np.minimum(day + lag, n_days - 1)], _NAT)
            ),
            "purpose": purpose,
            "_client_id": client_id,
            "_segment": segment,
            "_day": day,
            "_ref": rng.integers(100000, 1000000, n),
            "_tiebreak": rng.random(n),
        }
    )
    payments = payments.sort_values(["_day", "_tiebreak"], ignore_index=True)
    seq = np.arange(1, n + 1)
    payments.insert(0, "payment_id", [f"PMT{i:08d}" for i in seq])
    payments["end_to_end_id"] = [
        f"E2E{d:%Y%m%d}{i:06d}" for d, i in zip(payments["value_date"], seq, strict=True)
    ]
    payments["remittance_info"] = [
        _remittance(p, d, ref)
        for p, d, ref in zip(
            payments["purpose"], payments["value_date"], payments["_ref"], strict=True
        )
    ]
    return payments


def _remittance(purpose: str, value_date: pd.Timestamp, ref: int) -> str:
    month = f"{value_date:%b %Y}".upper()
    templates = {
        "supplier": f"INV {ref}",
        "customer_receipt": f"INV {ref}",
        "on_us_transfer": f"INV {ref}",
        "payroll": f"SALARIES {month}",
        "rent": f"RENT {month}",
        "tax": f"VAT Q{value_date.quarter} {value_date.year}",
        "dividend": f"DIVIDEND {value_date.year} INTERIM",
        "intercompany": f"INTERCOMPANY LOAN {ref}",
        "refund": f"REFUND CREDIT NOTE {ref}",
        "treasury": f"MM DEPOSIT {ref}" if ref % 2 else f"FX SETTLEMENT {ref}",
        "sweep": f"CASH SWEEP {value_date:%Y%m%d}",
    }
    return templates[purpose]


def _make_fees(
    cfg: GeneratorConfig,
    rng: np.random.Generator,
    payments: pd.DataFrame,
    instructions: pd.DataFrame,
    usd_per: np.ndarray,
) -> pd.DataFrame:
    p = payments[(payments["direction"] == "outbound") & payments["status"].isin(BOOKED_STATUSES)]
    rule = instructions[instructions["rule_type"] == "default_charge_bearer"]
    preferred = p["_client_id"].map(rule.set_index("client_id")["rule_value"]).to_numpy()
    keys, mix_p = _normalised(cfg.charge_bearer_mix)
    follow = pd.notna(preferred) & (rng.random(len(p)) < cfg.charge_bearer_follows_instruction)
    bearer = np.where(follow, preferred, rng.choice(keys, size=len(p), p=mix_p))
    sepa = (p["currency"] == SEPA_CURRENCY) & (p["instructed_currency"] == SEPA_CURRENCY)
    bearer = np.where(sepa, "SLEV", bearer)

    ccys = list(cfg.currencies)
    acct_ci = p["currency"].map(ccys.index).to_numpy()
    cross = (p["currency"] != p["instructed_currency"]).to_numpy()
    fee_usd = p["_segment"].map(lambda s: cfg.segments[s].fee_usd).to_numpy()
    fee_usd = fee_usd * np.where(cross, cfg.fee_cross_currency_multiplier, 1.0)
    zero_dec = np.isin(np.array(ccys), cfg.zero_decimal_currencies)
    fee = _round_ccy(fee_usd / usd_per[acct_ci, p["_day"].to_numpy()], zero_dec[acct_ci])
    return pd.DataFrame(
        {
            "payment_id": p["payment_id"].to_numpy(),
            "fee_amount": fee,
            "fee_currency": p["currency"].to_numpy(),
            "charge_bearer": bearer,
        }
    )


def _make_ledger(payments: pd.DataFrame) -> pd.DataFrame:
    b = payments[payments["status"].isin(BOOKED_STATUSES)]
    out, inn, internal = ((b["direction"] == d).to_numpy() for d in DIRECTIONS)
    cross = (b["currency"] != b["instructed_currency"]).to_numpy()
    amt, ccy = b["amount"].to_numpy(), b["currency"].to_numpy()
    iamt, iccy = b["instructed_amount"].to_numpy(), b["instructed_currency"].to_numpy()
    debtor, creditor = b["debtor_account"].to_numpy(), b["creditor_account"].to_numpy()
    nostro = b["instructed_currency"].map(nostro_account).to_numpy()
    fx_a = b["currency"].map(fx_position_account).to_numpy()
    fx_i = b["instructed_currency"].map(fx_position_account).to_numpy()

    legs = [  # (applies to, account, entry type, amount, currency)
        (out, debtor, DEBIT, amt, ccy),
        (out & cross, fx_a, CREDIT, amt, ccy),
        (out & cross, fx_i, DEBIT, iamt, iccy),
        (out, nostro, CREDIT, iamt, iccy),
        (inn, nostro, DEBIT, iamt, iccy),
        (inn & cross, fx_i, CREDIT, iamt, iccy),
        (inn & cross, fx_a, DEBIT, amt, ccy),
        (inn, creditor, CREDIT, amt, ccy),
        (internal, debtor, DEBIT, amt, ccy),
        (internal, creditor, CREDIT, amt, ccy),
    ]
    pid, booking = b["payment_id"].to_numpy(), b["booking_date"].to_numpy()
    original = pd.concat(
        [
            pd.DataFrame(
                {
                    "account_id": acct[m],
                    "payment_id": pid[m],
                    "amount": a[m],
                    "currency": c[m],
                    "booking_date": booking[m],
                    "entry_type": kind,
                    "is_reversal": False,
                    "_leg": leg,
                }
            )
            for leg, (m, acct, kind, a, c) in enumerate(legs)
        ],
        ignore_index=True,
    )
    returned = b.loc[b["status"] == "returned"].set_index("payment_id")["return_date"]
    reversal = original[original["payment_id"].isin(returned.index)].copy()
    reversal["entry_type"] = reversal["entry_type"].map({DEBIT: CREDIT, CREDIT: DEBIT})
    reversal["booking_date"] = reversal["payment_id"].map(returned)
    reversal["is_reversal"] = True

    ledger = pd.concat([original, reversal], ignore_index=True)
    ledger = ledger.sort_values(
        ["booking_date", "payment_id", "is_reversal", "_leg"], ignore_index=True
    )
    ledger.insert(0, "entry_id", [f"LE{i:09d}" for i in range(1, len(ledger) + 1)])
    return ledger.drop(columns="_leg")


def _make_statements(ledger: pd.DataFrame, payments: pd.DataFrame) -> pd.DataFrame:
    lines = ledger[ledger["account_id"].str.startswith(nostro_account(""))]
    p = payments.set_index("payment_id")
    value_date = np.where(
        lines["is_reversal"],
        lines["payment_id"].map(p["return_date"]),
        lines["payment_id"].map(p["value_date"]),
    )
    statements = pd.DataFrame(
        {
            "account_id": lines["account_id"].to_numpy(),
            "amount": lines["amount"].to_numpy(),
            "currency": lines["currency"].to_numpy(),
            "value_date": pd.to_datetime(value_date),
            # Holder's view of the nostro: the bank's DBIT (asset up) is a statement CRDT.
            "credit_debit_indicator": lines["entry_type"]
            .map({DEBIT: CREDIT, CREDIT: DEBIT})
            .to_numpy(),
            "reference": lines["payment_id"].map(p["end_to_end_id"]).to_numpy(),
        }
    )
    statements = statements.sort_values(
        ["account_id", "value_date", "reference"], ignore_index=True
    )
    statements.insert(0, "stmt_line_id", [f"SL{i:09d}" for i in range(1, len(statements) + 1)])
    return statements


def inject_exceptions(n: int, seed: int) -> None:
    """Corrupt ``n`` clean payments into realistic exceptions for the p2 agent to resolve.

    To be implemented in p2. The plan is to mutate the clean world in place and record each
    injected exception with its type and ground-truth resolution, so the agent can be scored.
    Candidate exception types, each grounded in how payments really break:

    - amount mismatch: an intermediary deducts charges (charge bearer CRED or SHAR), so the
      nostro statement shows less than the ledger
    - missing statement line: the ledger entry exists but the correspondent never reports it
    - value date mismatch: statement value date differs from the booked value date
    - duplicate payment: the same instruction submitted twice (same creditor, amount, reference)
    - unapplied inbound: credit on the nostro whose creditor account is unknown or closed
    - FX deviation: converted amount outside the client's fx_tolerance_bps standing instruction
    - missing or malformed remittance information

    Args:
        n: number of payments to turn into exceptions.
        seed: random seed, independent of the world seed, so exception sets can vary while
            the underlying world stays fixed.
    """
    raise NotImplementedError("inject_exceptions is implemented in p2_payments_agent")


# ---------------------------------------------------------------------------- write

_DDL = """
CREATE TABLE clients (
    client_id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL,
    segment VARCHAR NOT NULL,
    country VARCHAR NOT NULL,
    industry VARCHAR NOT NULL,
    onboard_date DATE NOT NULL
);
CREATE TABLE accounts (
    account_id VARCHAR PRIMARY KEY,
    client_id VARCHAR REFERENCES clients (client_id),  -- NULL for the bank's own accounts
    currency VARCHAR NOT NULL,
    account_type VARCHAR NOT NULL,
    open_date DATE NOT NULL
);
CREATE TABLE fx_rates (
    date DATE NOT NULL,
    ccy_pair VARCHAR NOT NULL,
    rate DECIMAL(18, 6) NOT NULL,
    PRIMARY KEY (date, ccy_pair)
);
CREATE TABLE payments (
    payment_id VARCHAR PRIMARY KEY,
    end_to_end_id VARCHAR NOT NULL UNIQUE,
    direction VARCHAR NOT NULL,
    debtor_account VARCHAR NOT NULL,
    debtor_name VARCHAR NOT NULL,
    creditor_account VARCHAR NOT NULL,
    creditor_name VARCHAR NOT NULL,
    amount DECIMAL(18, 2) NOT NULL,
    currency VARCHAR NOT NULL,
    instructed_amount DECIMAL(18, 2) NOT NULL,
    instructed_currency VARCHAR NOT NULL,
    value_date DATE NOT NULL,
    booking_date DATE,
    status VARCHAR NOT NULL,
    status_reason VARCHAR,
    return_date DATE,
    purpose VARCHAR NOT NULL,
    remittance_info VARCHAR
);
CREATE TABLE ledger_entries (
    entry_id VARCHAR PRIMARY KEY,
    account_id VARCHAR NOT NULL REFERENCES accounts (account_id),
    payment_id VARCHAR NOT NULL REFERENCES payments (payment_id),
    amount DECIMAL(18, 2) NOT NULL,
    currency VARCHAR NOT NULL,
    booking_date DATE NOT NULL,
    entry_type VARCHAR NOT NULL,
    is_reversal BOOLEAN NOT NULL
);
CREATE TABLE counterparty_statements (
    stmt_line_id VARCHAR PRIMARY KEY,
    account_id VARCHAR NOT NULL REFERENCES accounts (account_id),
    amount DECIMAL(18, 2) NOT NULL,
    currency VARCHAR NOT NULL,
    value_date DATE NOT NULL,
    credit_debit_indicator VARCHAR NOT NULL,
    reference VARCHAR NOT NULL
);
CREATE TABLE standing_instructions (
    client_id VARCHAR NOT NULL REFERENCES clients (client_id),
    rule_type VARCHAR NOT NULL,
    rule_value VARCHAR NOT NULL,
    PRIMARY KEY (client_id, rule_type)
);
CREATE TABLE fees (
    payment_id VARCHAR PRIMARY KEY REFERENCES payments (payment_id),
    fee_amount DECIMAL(18, 2) NOT NULL,
    fee_currency VARCHAR NOT NULL,
    charge_bearer VARCHAR NOT NULL
);
"""

TABLES = (  # insert order respects foreign keys
    "clients",
    "accounts",
    "fx_rates",
    "payments",
    "ledger_entries",
    "counterparty_statements",
    "standing_instructions",
    "fees",
)


def write_world(world: dict[str, pd.DataFrame], path: Path) -> None:
    """Write the tables to a new DuckDB file, replacing ``path`` only once it is complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".tmp.duckdb")
    tmp.unlink(missing_ok=True)
    with duckdb.connect(str(tmp)) as con:
        con.execute(_DDL)
        for table in TABLES:
            con.register("frame", world[table])
            con.execute(f"INSERT INTO {table} BY NAME SELECT * FROM frame")
            con.unregister("frame")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build the synthetic transaction-banking world.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    started = time.perf_counter()
    cfg = load_typed_config(GeneratorConfig, args.config)
    world = build_world(cfg)
    write_world(world, args.out)
    counts = ", ".join(f"{name}={len(world[name]):,}" for name in TABLES)
    print(f"Wrote {args.out} in {time.perf_counter() - started:.1f}s ({counts})")


if __name__ == "__main__":
    main()
