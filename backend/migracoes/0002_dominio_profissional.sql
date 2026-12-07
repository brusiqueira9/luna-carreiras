CREATE TABLE IF NOT EXISTS empresas (
    id uuid PRIMARY KEY,
    nome text NOT NULL,
    identificador_externo text,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS vagas (
    id uuid PRIMARY KEY,
    empresa_id uuid REFERENCES empresas(id),
    titulo text NOT NULL,
    origem text NOT NULL,
    situacao text NOT NULL DEFAULT 'nao_confirmada',
    criado_em timestamptz NOT NULL,
    atualizado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS avaliacoes_vagas (
    id uuid PRIMARY KEY,
    vaga_id uuid NOT NULL REFERENCES vagas(id),
    versao_politica text NOT NULL,
    justificativa text NOT NULL,
    pontuacao integer,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS candidaturas (
    id uuid PRIMARY KEY,
    vaga_id uuid REFERENCES vagas(id),
    situacao text NOT NULL DEFAULT 'descoberta',
    evidencias text NOT NULL DEFAULT '',
    criado_em timestamptz NOT NULL,
    atualizado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS documentos_candidatura (
    id uuid PRIMARY KEY,
    candidatura_id uuid NOT NULL REFERENCES candidaturas(id),
    tipo text NOT NULL,
    versao text NOT NULL,
    origem text NOT NULL,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS processos_seletivos (
    id uuid PRIMARY KEY,
    candidatura_id uuid REFERENCES candidaturas(id),
    situacao text NOT NULL DEFAULT 'nao_iniciado',
    etapa text,
    criado_em timestamptz NOT NULL,
    atualizado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS mensagens (
    id uuid PRIMARY KEY,
    registro_origem_id uuid NOT NULL REFERENCES registros_origem(id),
    assunto text NOT NULL,
    remetente text NOT NULL,
    destinatarios text NOT NULL DEFAULT '',
    conteudo text,
    situacao text NOT NULL DEFAULT 'relevante',
    criado_em timestamptz NOT NULL
);
