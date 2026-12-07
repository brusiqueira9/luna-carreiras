CREATE TABLE IF NOT EXISTS fontes (
    id uuid PRIMARY KEY,
    tipo text NOT NULL CHECK (tipo IN ('cerebro-drive', 'zoho-mail')),
    identificador text NOT NULL,
    situacao text NOT NULL DEFAULT 'ativa',
    cursor_sincronizacao text,
    ultima_sincronizacao timestamptz,
    UNIQUE (tipo, identificador)
);

CREATE TABLE IF NOT EXISTS registros_origem (
    id uuid PRIMARY KEY,
    fonte_id uuid NOT NULL REFERENCES fontes(id),
    identificador_externo text NOT NULL,
    caminho_origem text NOT NULL DEFAULT '',
    versao_origem text NOT NULL,
    hash_conteudo text NOT NULL,
    situacao text NOT NULL DEFAULT 'atual',
    observado_em timestamptz NOT NULL,
    UNIQUE (fonte_id, identificador_externo, versao_origem)
);

CREATE TABLE IF NOT EXISTS documentos_cerebro (
    id uuid PRIMARY KEY,
    registro_origem_id uuid NOT NULL REFERENCES registros_origem(id),
    titulo text NOT NULL,
    conteudo text NOT NULL,
    criado_em timestamptz NOT NULL,
    atualizado_em timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS evidencias_profissionais (
    id uuid PRIMARY KEY,
    documento_id uuid REFERENCES documentos_cerebro(id),
    tipo text NOT NULL,
    descricao text NOT NULL,
    fundamento text NOT NULL,
    criado_em timestamptz NOT NULL
);
