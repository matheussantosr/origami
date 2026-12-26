-- Repeated openings to be judged by a person: half from the most spread, half from the rest, chosen by hash.
-- The person sees three texts sent from different addresses, and not how many addresses there were: that number is what
-- the detection rule uses, and seeing it would make the answer agree with the rule for free.
CREATE TEMP TABLE firsts AS
SELECT hashed_ip, left(messages[1].content, 900) AS content,
    left(trim(regexp_replace(lower(left(messages[1].content, 600)), '[^\p{L}\p{N}]+', ' ', 'g')), 80) AS template
FROM read_parquet($raw)
WHERE NOT toxic;

CREATE TEMP TABLE spread AS
SELECT template, md5(template) AS id, count(DISTINCT hashed_ip) AS addresses, count(*) AS conversations,
    CASE WHEN count(DISTINCT hashed_ip) >= 100 THEN 'wide' ELSE 'narrow' END AS stratum
FROM firsts WHERE length(template) >= 60
GROUP BY template HAVING count(DISTINCT hashed_ip) >= 20;

CREATE TEMP TABLE chosen AS
SELECT * FROM (
    SELECT *, count(*) OVER (PARTITION BY stratum) AS stratum_size,
        row_number() OVER (PARTITION BY stratum ORDER BY md5(template || 'origami')) AS place
    FROM (  -- Group variants by their first 24 characters.
        SELECT *, row_number() OVER (PARTITION BY left(template, 24) ORDER BY addresses DESC, template) AS version
        FROM spread
    )
    WHERE version = 1
)
WHERE place <= $n;

CREATE TEMP TABLE examples AS
SELECT template, content, row_number() OVER (PARTITION BY template ORDER BY md5(hashed_ip || content)) AS place
FROM (SELECT template, hashed_ip, min(content) AS content FROM firsts
      WHERE template IN (SELECT template FROM chosen) GROUP BY template, hashed_ip);

SELECT id, stratum, stratum_size, addresses, conversations, chosen.template,
    (SELECT list(content ORDER BY e.place) FROM examples e WHERE e.template = chosen.template AND e.place <= 3) AS texts
FROM chosen ORDER BY md5('order' || id);
