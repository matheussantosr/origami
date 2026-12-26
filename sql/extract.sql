-- All Portuguese conversations, and about 3% of the English ones, chosen by the hash of their content.
-- "file_row" plus the file name identifies a row: conversation_hash repeats when the content repeats.
COPY (
    SELECT
        filename AS source_file,
        file_row_number AS file_row,
        conversation_hash,
        model,
        timestamp,
        language,
        turn,
        country,
        hashed_ip,
        redacted,
        toxic,
        list_transform(conversation, lambda m: {
            'role': m.role, 'content': m.content, 'language': m.language, 'toxic': m.toxic
        }) AS messages,
        detoxify_moderation AS detoxify,
        openai_moderation AS moderation
    FROM read_parquet($source, filename = true, file_row_number = true)
    WHERE language = 'Portuguese'
       OR (language = 'English' AND hash(conversation_hash) % 100 < 3)
) TO $target (FORMAT parquet, COMPRESSION zstd);
