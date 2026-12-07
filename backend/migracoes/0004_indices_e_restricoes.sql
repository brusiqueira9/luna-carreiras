CREATE INDEX IF NOT EXISTS idx_registros_origem_fonte_situacao
    ON registros_origem (fonte_id, situacao, observado_em DESC);

CREATE INDEX IF NOT EXISTS idx_tarefas_situacao_lease
    ON tarefas (situacao, lease_ate, criado_em);

CREATE INDEX IF NOT EXISTS idx_mensagens_situacao_criado
    ON mensagens (situacao, criado_em DESC);

CREATE INDEX IF NOT EXISTS idx_pendencias_situacao_criado
    ON pendencias (situacao, criado_em DESC);

CREATE INDEX IF NOT EXISTS idx_compromissos_intervalo
    ON compromissos (inicio, fim)
    WHERE situacao <> 'cancelado';

CREATE INDEX IF NOT EXISTS idx_eventos_auditoria_criado
    ON eventos_auditoria (criado_em DESC);

ALTER TABLE candidaturas
    ADD CONSTRAINT candidaturas_situacao_valida
    CHECK (situacao IN ('descoberta', 'em_revisao', 'confirmada', 'pendente', 'encerrada'));
