CREATE OR REPLACE VIEW payments_view AS
WITH payments AS (
    SELECT
        payment_id AS payment_id,
        status AS status,
        amount AS amount,
        currency AS currency,
        direction AS direction,
        instructed_amount AS instructed_amount,
        instructed_currency AS instructed_currency,
        booking_date AS booking_date,
        SUBSTRING(CAST(booking_date AS VARCHAR), 1, 7) AS booking_month,
        EXTRACT(year FROM booking_date) || '-Q' || EXTRACT(quarter FROM booking_date) AS booking_quarter,
        EXTRACT(year FROM booking_date) AS booking_year,
        CASE WHEN direction = 'inbound' THEN creditor_account ELSE debtor_account END AS client_account_id
    FROM bank.main.payments
),
accounts AS (
    SELECT
        account_id AS account_id,
        client_id AS client_id
    FROM bank.main.accounts
),
clients AS (
    SELECT
        client_id AS client_id,
        name AS client_name,
        segment AS client_type,
        country AS country,
        industry AS sector
    FROM bank.main.clients
),
fees AS (
    SELECT
        payment_id AS payment_id,
        fee_amount AS fee_amount
    FROM bank.main.fees
),
usd_rates AS (
    SELECT
        date AS date,
        currency AS currency,
        usd_per_unit AS usd_per_unit
    FROM (SELECT date,
       case when upper(ccy_pair) like ('%USD') then SUBSTRING(ccy_pair,1,3)
            else SUBSTRING(ccy_pair,4,3) end as currency,
       CASE when upper(ccy_pair) like ('%USD') then rate
            else 1/rate end as usd_per_unit
FROM BANK.MAIN.fx_rates
union all
      (SELECT DISTINCT date as date,
      'USD' as currency,
      1 as usd_per_unit
      FROM bank.main.fx_rates))
),
instructed_usd_rates AS (
    SELECT
        date AS date,
        currency AS currency,
        usd_per_unit AS usd_per_unit
    FROM (SELECT date,
       case when upper(ccy_pair) like ('%USD') then SUBSTRING(ccy_pair,1,3)
            else SUBSTRING(ccy_pair,4,3) end as currency,
       CASE when upper(ccy_pair) like ('%USD') then rate
            else 1/rate end as usd_per_unit
FROM BANK.MAIN.fx_rates
union all
      (SELECT DISTINCT date as date,
      'USD' as currency,
      1 as usd_per_unit
      FROM bank.main.fx_rates))
)
SELECT
    payments.payment_id,
    payments.status,
    payments.currency,
    payments.booking_date,
    payments.booking_month,
    payments.booking_quarter,
    payments.booking_year,
    clients.client_id,
    clients.client_name,
    clients.client_type,
    clients.country,
    clients.sector,
    fees.fee_amount * usd_rates.usd_per_unit AS fees_usd,
    CASE WHEN payments.direction = 'inbound' THEN -1 ELSE 1 END * (payments.amount * usd_rates.usd_per_unit - payments.instructed_amount * instructed_usd_rates.usd_per_unit) AS fx_margin_usd,
    case when payments.status in ('settled', 'returned') then payments.payment_id end AS payment_count,
    payments.amount * usd_rates.usd_per_unit AS payment_value_usd,
    COALESCE((fees.fee_amount * usd_rates.usd_per_unit), 0) + (CASE WHEN payments.direction = 'inbound' THEN -1 ELSE 1 END * (payments.amount * usd_rates.usd_per_unit - payments.instructed_amount * instructed_usd_rates.usd_per_unit)) AS revenue_usd
FROM payments
LEFT JOIN accounts ON payments.client_account_id = accounts.account_id
LEFT JOIN clients ON accounts.client_id = clients.client_id
LEFT JOIN fees ON payments.payment_id = fees.payment_id
LEFT JOIN usd_rates ON payments.booking_date = usd_rates.date AND payments.currency = usd_rates.currency
LEFT JOIN instructed_usd_rates ON payments.booking_date = instructed_usd_rates.date AND payments.instructed_currency = instructed_usd_rates.currency
