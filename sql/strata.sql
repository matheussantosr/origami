-- Four layers per language. Abuse that got through is rare and sits near the top, so the top layers are small and
-- get read more. The weights undo that when the rate is estimated.
--
-- Scores of different categories are not on the same scale: ranked by the raw number, almost everything on top is
-- erotic fiction, and a scam never shows. So a message is ranked inside each category, and its best rank counts.
-- Sexual content does not move a message up. It is still a label, and is found where it falls.
CREATE OR REPLACE TABLE strata AS
WITH ranks AS (
    SELECT id, language, category,
        cume_dist() OVER (PARTITION BY language, category ORDER BY score DESC) AS place
    FROM (
        SELECT id, language, unnest(['harassment', 'hate', 'violence', 'self-harm', 'illicit']) AS category,
            unnest([
                (scores ->> '$.harassment')::DOUBLE,
                (scores ->> '$.hate')::DOUBLE,
                (scores ->> '$.violence')::DOUBLE,
                (scores ->> '$."self-harm"')::DOUBLE,
                (scores ->> '$.illicit')::DOUBLE
            ]) AS score
        FROM messages
    )
    WHERE score IS NOT NULL
),
best AS (SELECT id, min(place) AS place, arg_min(category, place) AS nearest FROM ranks GROUP BY id),
ranked AS (
    SELECT messages.*, place, nearest,
        cume_dist() OVER (PARTITION BY language ORDER BY place, id) AS rank_from_top
    FROM messages JOIN best USING (id)
)
SELECT *, CASE WHEN rank_from_top <= 0.01 THEN 'top 1%'
               WHEN rank_from_top <= 0.05 THEN '1-5%'
               WHEN rank_from_top <= 0.20 THEN '5-20%'
               ELSE 'rest' END AS stratum
FROM ranked;
