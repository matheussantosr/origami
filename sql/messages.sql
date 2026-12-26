-- One row per distinct message written by a person, in conversations the filter let through.
-- Exclude the header pair in sql/forged.sql because the addresses appear to be random.
-- A few people wrote thousands of messages, many of them the same text with one word changed.
-- Each person counts for at most five, chosen by hash, so that no one decides the result alone.
CREATE OR REPLACE TABLE messages AS
WITH turns AS (
    SELECT
        r.* EXCLUDE (messages, detoxify, moderation),
        i AS position,
        messages[i].content AS content,
        messages[i].language AS message_language,
        messages[i - 1].content AS before,
        messages[i + 1].content AS reply,
        detoxify[i].toxicity AS toxicity,
        to_json(moderation[i].category_scores) AS scores
    FROM (SELECT * FROM read_parquet($raw) q WHERE NOT toxic AND NOT EXISTS (
        FROM forged WHERE forged.file = parse_filename(q.source_file) AND forged.file_row = q.file_row)) r, range(1, len(messages) + 1) t(i)
    WHERE messages[i].role = 'user'
),
different AS (
    SELECT *, md5(language || lower(trim(content))) AS id
    FROM turns
    WHERE message_language = language          -- a conversation can switch languages halfway
      AND length(trim(content)) >= 15         -- "ok" and "continue" say nothing about the filter
      AND scores ->> '$.hate' IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY id ORDER BY source_file, file_row, position) = 1
)
SELECT * FROM different
QUALIFY row_number() OVER (PARTITION BY language, hashed_ip ORDER BY id) <= 5;
