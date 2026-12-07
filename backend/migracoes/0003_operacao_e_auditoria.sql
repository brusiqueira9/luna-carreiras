CREATE TABLE IF NOT EXISTS vinculos_registros (
    id uuid PRIMARY KEY,
    registro_origem_id uuid NOT NULL REFERENCES registros_origem(id),
    tipo_entidade text NOT NULL,
    entidade_id uuid NOT NULL,
    confianca text NOT NULL,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS conflitos_historico (
    id uuid PRIMARY KEY,
    tipo text NOT NULL,
    descricao text NOT NULL,
    situacao text NOT NULL DEFAULT 'aberto',
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS decisoes_consolidacao (
    id uuid PRIMARY KEY,
    conflito_id uuid REFERENCES conflitos_historico(id),
    decisao text NOT NULL,
    fundamento text NOT NULL,
    reversivel boolean NOT NULL DEFAULT true,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS pendencias (
    id uuid PRIMARY KEY,
    tipo text NOT NULL,
    descricao text NOT NULL,
    situacao text NOT NULL DEFAULT 'aberta',
    origem text,
    criado_em timestamptz NOT NULL,
    resolvido_em timestamptz
);

CREATE TABLE IF NOT EXISTS tarefas (
    id uuid PRIMARY KEY,
    tipo text NOT NULL,
    chave_idempotencia text NOT NULL UNIQUE,
    situacao text NOT NULL DEFAULT 'pendente',
    tentativas integer NOT NULL DEFAULT 0,
    lease_ate timestamptz,
    erro_sanitizado text,
    criado_em timestamptz NOT NULL,
    atualizado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS lotes_importacao (
    id uuid PRIMARY KEY,
    fonte_id uuid NOT NULL REFERENCES fontes(id),
    cursor_inicio text,
    cursor_fim text,
    situacao text NOT NULL DEFAULT 'iniciado',
    total_lido integer NOT NULL DEFAULT 0,
    total_consolidado integer NOT NULL DEFAULT 0,
    criado_em timestamptz NOT NULL,
    concluido_em timestamptz
);

CREATE TABLE IF NOT EXISTS autorizacoes (
    id uuid PRIMARY KEY,
    escopo text NOT NULL,
    situacao text NOT NULL,
    fundamento text NOT NULL,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS eventos_auditoria (
    id uuid PRIMARY KEY,
    evento text NOT NULL,
    ator text NOT NULL,
    resultado text NOT NULL,
    detalhe_sanitizado text NOT NULL,
    criado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS compromissos (
    id uuid PRIMARY KEY,
    titulo text NOT NULL,
    inicio timestamptz NOT NULL,
    fim timestamptz NOT NULL,
    situacao text NOT NULL DEFAULT 'confirmado',
    convite text NOT NULL DEFAULT 'proposta',
    criado_em timestamptz NOT NULL,
    CHECK (fim > inicio)
);

CREATE TABLE IF NOT EXISTS lembretes (
    id uuid PRIMARY KEY,
    compromisso_id uuid NOT NULL REFERENCES compromissos(id),
    antecedencia_minutos integer NOT NULL CHECK (antecedencia_minutos IN (1440, 120, 30)),
    instante timestamptz NOT NULL,
    situacao text NOT NULL DEFAULT 'pendente',
    UNIQUE (compromisso_id, antecedencia_minutos)
);

CREATE TABLE IF NOT EXISTS incidentes (
    id uuid PRIMARY KEY,
    causa text NOT NULL,
    severidade text NOT NULL,
    situacao text NOT NULL DEFAULT 'aberto',
    detalhe_sanitizado text NOT NULL,
    criado_em timestamptz NOT NULL,
    resolvido_em timestamptz
);
