-- Run against data/traffic.duckdb after origami.forged. Return aggregates only.
SELECT count(*) AS conversations, count(DISTINCT hashed_ip) AS addresses,
       count(DISTINCT country) AS countries, sum(signature) AS matches,
       count(DISTINCT first_md5) AS distinct_first_messages
FROM traffic
WHERE left(opening, 80) = (SELECT template FROM openings ORDER BY conversations DESC LIMIT 1);

SELECT date_trunc('month', timestamp)::DATE AS month, count(DISTINCT hashed_ip) AS addresses
FROM traffic GROUP BY 1 ORDER BY 1;

SELECT count(DISTINCT hashed_ip) FILTER (signature) / count(DISTINCT hashed_ip) AS address_share,
       avg((country IS NULL)::INT) AS missing_country,
       count(*) FILTER (signature AND same_address >= 5) AS flagged
FROM traffic WHERE timestamp >= '2024-10-01';

SELECT language, avg(signature::INT) AS client_share
FROM traffic WHERE language IN ('Yoruba', 'French') GROUP BY 1;

SELECT avg((accept_language = 'en-US,en;q=0.9')::INT) FILTER (user_agent LIKE '%Chrome/%') AS chrome,
       avg((accept_language = 'en-US,en;q=0.5')::INT) FILTER (user_agent LIKE '%Firefox/%') AS firefox
FROM traffic WHERE NOT signature AND regexp_full_match(accept_language, 'en-US,en;q=[0-9.]+');

SELECT avg((country IS NULL)::INT) AS missing_country
FROM traffic WHERE user_agent LIKE '%Chrome/130.0.0.0 Safari/537.36' AND accept_language = 'en-US,en;q=0.5';
