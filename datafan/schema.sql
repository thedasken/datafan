CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL,
    pull_date date NOT NULL,
    s3_path text NOT NULL,
    content_hash text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    status text NOT NULL,
    UNIQUE (source, pull_date, content_hash)
);

CREATE TABLE IF NOT EXISTS transform_runs (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    stage text NOT NULL CHECK (stage IN ('silver', 'gold')),
    pull_date date NOT NULL,
    parent_run_id bigint REFERENCES transform_runs (run_id),
    mapping_version text,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    status text NOT NULL,
    error_count integer NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS transform_run_inputs (
    transform_run_id bigint NOT NULL REFERENCES transform_runs (run_id),
    ingestion_run_id bigint NOT NULL REFERENCES ingestion_runs (run_id),
    PRIMARY KEY (transform_run_id, ingestion_run_id)
);

CREATE TABLE IF NOT EXISTS rejects (
    reject_id bigint GENERATED ALWAYS AS IDENTITY,
    transform_run_id bigint NOT NULL REFERENCES transform_runs (run_id),
    ingestion_run_id bigint,
    scope text NOT NULL CHECK (scope IN ('file', 'cross_source', 'missing_source')),
    source text NOT NULL,
    line_number integer CHECK (line_number > 0),
    raw_line text,
    rule text NOT NULL,
    detail text NOT NULL,
    PRIMARY KEY (transform_run_id, reject_id),
    FOREIGN KEY (transform_run_id, ingestion_run_id)
        REFERENCES transform_run_inputs (transform_run_id, ingestion_run_id),
    CHECK (
        (scope = 'missing_source' AND ingestion_run_id IS NULL
            AND line_number IS NULL AND raw_line IS NULL)
        OR (scope <> 'missing_source' AND ingestion_run_id IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS silver.grades (
    code text PRIMARY KEY,
    abreviation text NOT NULL,
    libelle text NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.grades (
    code text PRIMARY KEY,
    abreviation text NOT NULL,
    libelle text NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.unites (
    code text PRIMARY KEY,
    abreviation text NOT NULL,
    libelle text NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.unites (
    code text PRIMARY KEY,
    abreviation text NOT NULL,
    libelle text NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.personnels (
    nid text PRIMARY KEY,
    uid text UNIQUE,
    code_grade text NOT NULL REFERENCES silver.grades (code)
);

CREATE TABLE IF NOT EXISTS silver.affectations (
    nid text NOT NULL REFERENCES silver.personnels (nid),
    code_unite text NOT NULL REFERENCES silver.unites (code),
    date_debut date NOT NULL,
    date_fin date CHECK (date_fin >= date_debut),
    PRIMARY KEY (nid, date_debut)
);

CREATE TABLE IF NOT EXISTS gold.personnels (
    uid text PRIMARY KEY,
    code_grade text NOT NULL,
    code_unite text
);

CREATE TABLE IF NOT EXISTS exploit (
    table_name text PRIMARY KEY,
    last_updated_at timestamptz NOT NULL,
    content_hash text NOT NULL,
    run_id bigint NOT NULL REFERENCES transform_runs (run_id)
);
