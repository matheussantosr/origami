-- A template: at least 60 characters of opening, sent from 20 addresses or more. Whether a machine sent it is a
-- separate question. People also copy popular prompts from each other.
CREATE OR REPLACE TABLE openings AS
SELECT
    left(opening, 80) AS template,
    count(*) AS conversations,
    count(DISTINCT hashed_ip) AS addresses,
    count(*) / count(DISTINCT hashed_ip) AS per_address,
    count(DISTINCT country) AS countries,
    count(DISTINCT user_agent) AS browsers,
    count(DISTINCT first_md5) / count(*) AS distinct_texts,
    avg((turn = 1)::INT) AS single_turn,
    count(DISTINCT date_trunc('day', timestamp)) AS active_days,
    min(timestamp) AS first_seen,
    max(timestamp) AS last_seen,
    max(per_hour) AS busiest_hour
FROM (
    SELECT *, count(*) OVER (PARTITION BY left(opening, 80), date_trunc('hour', timestamp)) AS per_hour
    FROM fingerprints
    WHERE length(opening) >= 60
)
GROUP BY template
HAVING addresses >= 20;
