-- PDF opcional anexado pelo titular a uma candidatura cadastrada manualmente.
CREATE TABLE IF NOT EXISTS anexos_candidatura (
    id uuid PRIMARY KEY,
    candidatura_id uuid NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    tipo text NOT NULL CHECK (tipo = 'curriculo'),
    nome_arquivo text NOT NULL,
    conteudo bytea NOT NULL,
    hash_sha256 text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    UNIQUE(candidatura_id, tipo)
);
