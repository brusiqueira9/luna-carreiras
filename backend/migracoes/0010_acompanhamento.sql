-- Histórico operacional separado das fontes importadas; somente adições.
CREATE TABLE eventos_acompanhamento (
    id uuid PRIMARY KEY,
    sequencia bigserial UNIQUE NOT NULL,
    candidatura_id uuid NOT NULL REFERENCES candidaturas(id),
    tipo text NOT NULL,
    dados jsonb NOT NULL DEFAULT '{}',
    data_fato date,
    origem text NOT NULL CHECK (origem IN ('manual','email','agenda')),
    mensagem_id uuid REFERENCES mensagens(id),
    compensacao_de uuid UNIQUE REFERENCES eventos_acompanhamento(id),
    chave text UNIQUE NOT NULL,
    resumo_sha256 text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX eventos_acompanhamento_candidatura ON eventos_acompanhamento(candidatura_id,sequencia);
CREATE TABLE referencias_acompanhamento (
    id uuid PRIMARY KEY,
    candidatura_id uuid NOT NULL REFERENCES candidaturas(id),
    remetente text NOT NULL,
    protocolo text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    UNIQUE(remetente,protocolo)
);
CREATE TABLE mensagens_acompanhamento (
    mensagem_id uuid PRIMARY KEY REFERENCES mensagens(id),
    situacao text NOT NULL,
    motivo text NOT NULL,
    candidatura_id uuid REFERENCES candidaturas(id),
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE compromissos ADD COLUMN candidatura_id uuid REFERENCES candidaturas(id);
ALTER TABLE compromissos ADD COLUMN detalhes_entrevista jsonb NOT NULL DEFAULT '{}';
