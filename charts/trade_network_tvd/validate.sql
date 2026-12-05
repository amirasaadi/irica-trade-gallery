-- تطبیق مستقل واردات، همهٔ صنایع، شبکهٔ کامل HS8 و مقایسهٔ ماه‌به‌ماه.
WITH relationship AS MATERIALIZED (
  SELECT year * 12 + month - 1 AS period, hs_code, country, customs_name,
         sum(dollar_value) AS net
  FROM public.trade_clean
  WHERE trade_type = 'واردات'
    AND (year, month) BETWEEN (1401, 12) AND (1404, 10)
  GROUP BY 1, 2, 3, 4
), totals AS (
  SELECT period, sum(net) AS net, sum(net) FILTER (WHERE net > 0) AS positive,
         count(*) FILTER (WHERE net > 0) AS active
  FROM relationship GROUP BY period
), normalized AS MATERIALIZED (
  SELECT r.period, r.hs_code, r.country, r.customs_name, r.net / t.positive AS share
  FROM relationship AS r JOIN totals AS t USING (period)
  WHERE r.net > 0
), difference AS (
  SELECT coalesce(c.period, p.period + 1) AS period,
         abs(coalesce(c.share, 0) - coalesce(p.share, 0)) AS delta
  FROM normalized AS c
  FULL JOIN normalized AS p
    ON c.period = p.period + 1 AND c.hs_code = p.hs_code
       AND c.country = p.country AND c.customs_name = p.customs_name
), distance AS (
  SELECT period, 50 * sum(delta) AS tvd
  FROM difference
  WHERE period BETWEEN 1402 * 12 AND 1404 * 12 + 9
  GROUP BY period
)
SELECT d.period / 12 AS year, d.period % 12 + 1 AS month, d.tvd,
       b.active, c.active, b.net, c.net, b.positive, c.positive
FROM distance AS d
JOIN totals AS b ON b.period = d.period - 1
JOIN totals AS c ON c.period = d.period
ORDER BY year, month;
