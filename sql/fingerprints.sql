-- One short row per conversation of the whole dataset: how it opens, when, and where the request came from.
-- The opening is lowercase letters and digits only, so spacing and punctuation do not hide a repeated text.
COPY (
    SELECT
        filename AS source_file,
        file_row_number AS file_row,
        timestamp,
        model,
        language,
        turn,
        country,
        hashed_ip,
        header."user-agent" AS user_agent,
        header."accept-language" AS accept_language,
        length(conversation[1].content) AS first_length,
        md5(conversation[1].content) AS first_md5,
        left(trim(regexp_replace(lower(left(conversation[1].content, 600)), '[^\p{L}\p{N}]+', ' ', 'g')), 120) AS opening
    FROM read_parquet($source, filename = true, file_row_number = true)
) TO $target (FORMAT parquet, COMPRESSION zstd);
