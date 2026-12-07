-- Aditiva: nao reclassifica candidaturas nem altera scores historicos.
CREATE TABLE IF NOT EXISTS oportunidades (
    id uuid PRIMARY KEY REFERENCES vagas(id),
    url_canonica text NOT NULL UNIQUE,
    fonte text NOT NULL,
    empresa text NOT NULL,
    titulo text NOT NULL,
    descricao text NOT NULL,
    cidade text,
    modalidade text,
    nivel text,
    regime text,
    salario_minimo numeric,
    salario_maximo numeric,
    unidade_salario text,
    publicada_em timestamptz,
    valida_ate timestamptz,
    verificada_em timestamptz NOT NULL,
    estado text NOT NULL DEFAULT 'acessivel',
    curadoria text NOT NULL DEFAULT 'nova' CHECK(curadoria IN ('nova','priorizada','revisar','arquivada')),
    hash_fonte text NOT NULL,
    metadados jsonb NOT NULL DEFAULT '{}',
    criada_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS versoes_oportunidade (
    id uuid PRIMARY KEY,
    oportunidade_id uuid NOT NULL REFERENCES oportunidades(id),
    hash_fonte text NOT NULL,
    evidencia jsonb NOT NULL,
    observada_em timestamptz NOT NULL,
    UNIQUE(oportunidade_id,hash_fonte)
);
ALTER TABLE avaliacoes_vagas ADD COLUMN IF NOT EXISTS detalhes jsonb;
ALTER TABLE avaliacoes_vagas ADD COLUMN IF NOT EXISTS hash_avaliacao text;
CREATE UNIQUE INDEX IF NOT EXISTS avaliacoes_novas_idempotentes
    ON avaliacoes_vagas(vaga_id,hash_avaliacao) WHERE hash_avaliacao IS NOT NULL;
CREATE TABLE IF NOT EXISTS comandos_inteligencia (
    tarefa_id uuid PRIMARY KEY REFERENCES tarefas(id),
    dados jsonb NOT NULL,
    resultado jsonb,
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS preparacoes (
    id uuid PRIMARY KEY,
    oportunidade_id uuid NOT NULL REFERENCES oportunidades(id),
    tarefa_id uuid NOT NULL REFERENCES tarefas(id),
    tipo text NOT NULL CHECK(tipo IN ('curriculo','entrevista','formulario')),
    versao integer NOT NULL,
    situacao text NOT NULL DEFAULT 'revisao_humana',
    conteudo jsonb NOT NULL,
    fontes jsonb NOT NULL,
    html text,
    pdf bytea,
    hash_artefato text,
    criado_em timestamptz NOT NULL DEFAULT now(),
    revisado_em timestamptz,
    UNIQUE(tarefa_id,tipo),
    UNIQUE(oportunidade_id,tipo,versao)
);
CREATE TABLE IF NOT EXISTS preferencias_preparacao (
    id text PRIMARY KEY DEFAULT 'pessoal',
    estilo text NOT NULL DEFAULT 'natural' CHECK(estilo IN ('natural','objetivo','detalhado')),
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS avaliacoes_ia_local (
    id uuid PRIMARY KEY,
    modelo text NOT NULL,
    versao_servidor text NOT NULL,
    metricas jsonb NOT NULL,
    selecionado boolean NOT NULL DEFAULT false,
    criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS oportunidades_prioridade_regional ON oportunidades(cidade,curadoria,verificada_em);
CREATE INDEX IF NOT EXISTS preparacoes_por_oportunidade ON preparacoes(oportunidade_id,criado_em DESC);
