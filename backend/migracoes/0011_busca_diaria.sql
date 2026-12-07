-- Configuração e memória da rotina; não reescreve oportunidades ou candidaturas.
CREATE TABLE configuracao_busca (
    id integer PRIMARY KEY CHECK (id=1),
    ativa boolean NOT NULL DEFAULT true,
    hora integer NOT NULL DEFAULT 14 CHECK (hora BETWEEN 14 AND 22),
    fontes text[] NOT NULL,
    dia_agendado date,
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
INSERT INTO configuracao_busca(id,fontes) VALUES(1,ARRAY['regional-1','regional-2','regional-3','regional-4','regional-5','jobicy','remotive']);
CREATE TABLE execucoes_busca (
    tarefa_id uuid PRIMARY KEY REFERENCES tarefas(id),
    origem text NOT NULL CHECK (origem IN ('diaria','manual')),
    configuracao jsonb NOT NULL,
    prevista_em timestamptz NOT NULL,
    situacao text NOT NULL DEFAULT 'agendada',
    resultado jsonb,
    iniciada_em timestamptz,
    concluida_em timestamptz,
    criada_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE estado_fontes_busca (
    fonte_id text PRIMARY KEY,
    tentativa_em timestamptz NOT NULL,
    ultima_valida_em timestamptz,
    ultimo_resultado_valido jsonb,
    resultado jsonb NOT NULL
);
