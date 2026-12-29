-- The state recorded for each conversation, which fingerprints.sql leaves out. Needed to reproduce a published filter.
COPY (
    SELECT filename AS source_file, file_row_number AS file_row, state
    FROM read_parquet($source, filename = true, file_row_number = true)
) TO $target (FORMAT parquet, COMPRESSION zstd);
