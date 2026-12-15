"""Invariants of the synthetic world, checked on a small build of the real config."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from shared.config import deep_merge, read_yaml
from shared.generator import (
    GeneratorConfig,
    build_world,
    business_days,
    inject_exceptions,
    write_world,
)

CONFIG = Path(__file__).parents[2] / "configs" / "generator.yaml"
SMALL = {
    "months": 6,
    "n_clients": 60,
    "n_accounts": 220,
    "n_payments": 4000,
    "min_account_history_days": 30,
}


@pytest.fixture(scope="module")
def cfg() -> GeneratorConfig:
    return GeneratorConfig.model_validate(deep_merge(read_yaml(CONFIG), SMALL))


@pytest.fixture(scope="module")
def con(cfg, tmp_path_factory):
    path = tmp_path_factory.mktemp("world") / "bank.duckdb"
    write_world(build_world(cfg), path)
    with duckdb.connect(str(path), read_only=True) as connection:
        yield connection


def scalar(con, sql: str):
    return con.execute(sql).fetchone()[0]


def test_row_counts(con, cfg):
    n_ccy = len(cfg.currencies)
    n_business_days = len(business_days(cfg))
    assert scalar(con, "SELECT count(*) FROM clients") == cfg.n_clients
    client_owned = "SELECT count(*) FROM accounts WHERE client_id IS NOT NULL"
    bank_owned = "SELECT count(*) FROM accounts WHERE client_id IS NULL"
    assert scalar(con, client_owned) == cfg.n_accounts
    assert scalar(con, bank_owned) == 2 * n_ccy  # one nostro and one FX position per currency
    assert scalar(con, "SELECT count(*) FROM payments") == cfg.n_payments
    assert scalar(con, "SELECT count(*) FROM fx_rates") == n_business_days * len(cfg.fx_pairs)
    outbound_booked = scalar(
        con,
        "SELECT count(*) FROM payments "
        "WHERE direction = 'outbound' AND status IN ('settled', 'returned')",
    )
    assert scalar(con, "SELECT count(*) FROM fees") == outbound_booked
    assert scalar(con, "SELECT count(DISTINCT client_id) FROM accounts") == cfg.n_clients


ORPHAN_QUERIES = {
    "account without client": """
        SELECT count(*) FROM accounts a LEFT JOIN clients c USING (client_id)
        WHERE a.client_id IS NOT NULL AND c.client_id IS NULL""",
    "payment with no client account on either side": """
        SELECT count(*) FROM payments p
        WHERE p.debtor_account NOT IN (SELECT account_id FROM accounts)
          AND p.creditor_account NOT IN (SELECT account_id FROM accounts)""",
    "internal payment with an unknown account": """
        SELECT count(*) FROM payments p WHERE direction = 'internal' AND (
            p.debtor_account NOT IN (SELECT account_id FROM accounts)
            OR p.creditor_account NOT IN (SELECT account_id FROM accounts))""",
    "ledger entry with unknown account or payment": """
        SELECT count(*) FROM ledger_entries l
        WHERE l.account_id NOT IN (SELECT account_id FROM accounts)
           OR l.payment_id NOT IN (SELECT payment_id FROM payments)""",
    "statement line not on a nostro": """
        SELECT count(*) FROM counterparty_statements s JOIN accounts a USING (account_id)
        WHERE a.account_type <> 'nostro'""",
    "fee or instruction with unknown parent": """
        SELECT (SELECT count(*) FROM fees WHERE payment_id NOT IN (SELECT payment_id FROM payments))
             + (SELECT count(*) FROM standing_instructions
                WHERE client_id NOT IN (SELECT client_id FROM clients))""",
    "account opened before its client was onboarded": """
        SELECT count(*) FROM accounts a JOIN clients c USING (client_id)
        WHERE a.open_date < c.onboard_date""",
    "payment dated before its account opened": """
        SELECT count(*) FROM payments p JOIN accounts a
          ON a.account_id IN (p.debtor_account, p.creditor_account)
        WHERE p.value_date < a.open_date""",
    "payment on a weekend": "SELECT count(*) FROM payments WHERE isodow(value_date) > 5",
}


@pytest.mark.parametrize("check", ORPHAN_QUERIES)
def test_referential_integrity(con, check):
    assert scalar(con, ORPHAN_QUERIES[check]) == 0, check


def test_unbooked_payments_have_no_ledger_or_statement(con):
    assert (
        scalar(
            con,
            """SELECT count(*) FROM ledger_entries l JOIN payments p USING (payment_id)
           WHERE p.status IN ('rejected', 'pending')""",
        )
        == 0
    )
    assert (
        scalar(
            con,
            """SELECT count(*) FROM payments
           WHERE (status IN ('rejected', 'pending')) <> (booking_date IS NULL)""",
        )
        == 0
    )


def test_every_payment_balances_per_currency(con):
    unbalanced = scalar(
        con,
        """SELECT count(*) FROM (
               SELECT payment_id, currency,
                      sum(CASE entry_type WHEN 'DBIT' THEN amount ELSE -amount END) AS net
               FROM ledger_entries GROUP BY payment_id, currency
           ) WHERE net <> 0""",
    )
    assert unbalanced == 0


def test_clean_payments_reconcile_ledger_to_statement(con):
    """Each nostro ledger entry of a settled payment matches exactly one statement line."""
    nostro_entries = """
        SELECT l.account_id, l.amount, l.currency, p.value_date, p.end_to_end_id AS reference,
               CASE l.entry_type WHEN 'DBIT' THEN 'CRDT' ELSE 'DBIT' END AS indicator
        FROM ledger_entries l
        JOIN payments p USING (payment_id)
        JOIN accounts a ON a.account_id = l.account_id
        WHERE a.account_type = 'nostro' AND p.status = 'settled'"""
    statement_lines = """
        SELECT s.account_id, s.amount, s.currency, s.value_date, s.reference,
               s.credit_debit_indicator AS indicator
        FROM counterparty_statements s
        JOIN payments p ON p.end_to_end_id = s.reference
        WHERE p.status = 'settled'"""
    matched = scalar(
        con,
        f"SELECT count(*) FROM ({nostro_entries}) JOIN ({statement_lines}) "
        "USING (account_id, amount, currency, value_date, reference, indicator)",
    )
    n_entries = scalar(con, f"SELECT count(*) FROM ({nostro_entries})")
    n_lines = scalar(con, f"SELECT count(*) FROM ({statement_lines})")
    assert n_entries > 0
    assert matched == n_entries == n_lines


def test_returned_payments_are_fully_reversed(con):
    net = con.execute(
        """SELECT count(*) FROM (
               SELECT l.payment_id, l.account_id,
                      sum(CASE l.entry_type WHEN 'DBIT' THEN l.amount ELSE -l.amount END) AS net
               FROM ledger_entries l JOIN payments p USING (payment_id)
               WHERE p.status = 'returned' GROUP BY ALL
           ) WHERE net <> 0"""
    ).fetchone()[0]
    assert net == 0
    assert scalar(con, "SELECT count(*) FROM payments WHERE status = 'returned'") > 0


def test_cross_currency_amounts_follow_fx_table(con, cfg):
    fx = con.execute("SELECT date, ccy_pair, rate FROM fx_rates").df()
    usd_per = {}
    for pair, g in fx.groupby("ccy_pair"):
        rates = g.set_index("date")["rate"].astype(float)
        if pair.endswith("USD"):
            usd_per[pair[:3]] = rates
        else:
            usd_per[pair[3:]] = 1.0 / rates
    p = con.execute(
        "SELECT * FROM payments WHERE currency <> instructed_currency AND direction <> 'internal'"
    ).df()
    assert len(p) > 0

    def to_usd(ccy, dates):
        if ccy == "USD":
            return pd.Series(1.0, index=dates.index)
        return dates.map(usd_per[ccy])

    rate_i = pd.concat([to_usd(c, g["value_date"]) for c, g in p.groupby("instructed_currency")])
    rate_a = pd.concat([to_usd(c, g["value_date"]) for c, g in p.groupby("currency")])
    mid = p["instructed_amount"].astype(float) * rate_i / rate_a
    deviation = (p["amount"].astype(float) / mid - 1).abs()
    max_spread = max(s.fx_spread_bps for s in cfg.segments.values()) / 1e4
    assert (deviation <= max_spread + 0.002).all()  # rounding headroom (JPY has no decimals)


def test_build_is_deterministic(cfg):
    first, second = build_world(cfg), build_world(cfg)
    for table in first:
        pd.testing.assert_frame_equal(first[table], second[table])


def test_seed_changes_the_world(cfg):
    other = cfg.model_copy(update={"seed": cfg.seed + 1})
    assert not build_world(cfg)["payments"].equals(build_world(other)["payments"])


def test_inconsistent_config_is_rejected():
    raw = deep_merge(read_yaml(CONFIG), {**SMALL, "n_accounts": 10})
    with pytest.raises(ValueError, match="n_accounts"):
        GeneratorConfig.model_validate(raw)


def test_inject_exceptions_is_a_stub():
    with pytest.raises(NotImplementedError):
        inject_exceptions(n=10, seed=1)
