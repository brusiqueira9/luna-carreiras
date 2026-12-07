-- Aditiva; as evidências da Entrega 1 e 2 permanecem intactas.
CREATE TABLE IF NOT EXISTS capacidade_comunicacao (
 id text PRIMARY KEY DEFAULT 'zoho', dados jsonb NOT NULL, verificada_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS propostas_candidatura (
 id uuid PRIMARY KEY, oportunidade_id uuid NOT NULL REFERENCES oportunidades(id),
 preparacao_id uuid NOT NULL REFERENCES preparacoes(id),
 ensaio_id uuid REFERENCES ensaios_experiencia(id),
 modo text NOT NULL CHECK(modo IN ('real','ensaio')),
 canal text NOT NULL CHECK(canal IN ('email','portal_manual')),
 versao integer NOT NULL, conteudo jsonb NOT NULL, resumo_sha256 text NOT NULL,
 bloqueios jsonb NOT NULL, situacao text NOT NULL DEFAULT 'revisao',
 desafio uuid NOT NULL, expira_em timestamptz NOT NULL,
 aprovada_em timestamptz, iniciada_em timestamptz, requisicao_em timestamptz,
 concluida_em timestamptz, recibo jsonb,
 criada_em timestamptz NOT NULL DEFAULT now(), atualizada_em timestamptz NOT NULL DEFAULT now(),
 CHECK((modo='ensaio')=(ensaio_id IS NOT NULL)),
 UNIQUE(oportunidade_id,modo,versao)
);
CREATE UNIQUE INDEX IF NOT EXISTS envio_unico_por_vaga ON propostas_candidatura(oportunidade_id)
 WHERE modo='real' AND situacao IN ('aprovada','executando','resultado_incerto','aceita_provedor');
CREATE INDEX IF NOT EXISTS propostas_por_vaga ON propostas_candidatura(oportunidade_id,criada_em DESC);
CREATE TABLE IF NOT EXISTS eventos_candidatura (
 id bigserial PRIMARY KEY, proposta_id uuid NOT NULL REFERENCES propostas_candidatura(id),
 evento text NOT NULL, dados jsonb NOT NULL DEFAULT '{}', criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS respostas_candidatura (
 proposta_id uuid NOT NULL REFERENCES propostas_candidatura(id),
 mensagem_id uuid NOT NULL REFERENCES mensagens(id),
 natureza text NOT NULL CHECK(natureza IN ('referencia_confirmada','possivel_resposta')),
 criada_em timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(proposta_id,mensagem_id)
);
CREATE OR REPLACE FUNCTION preservar_revisao_candidatura() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF ROW(NEW.conteudo,NEW.resumo_sha256,NEW.modo,NEW.canal,NEW.oportunidade_id,NEW.preparacao_id,NEW.ensaio_id,NEW.versao,NEW.desafio,NEW.expira_em)
 IS DISTINCT FROM ROW(OLD.conteudo,OLD.resumo_sha256,OLD.modo,OLD.canal,OLD.oportunidade_id,OLD.preparacao_id,OLD.ensaio_id,OLD.versao,OLD.desafio,OLD.expira_em) THEN
   RAISE EXCEPTION 'Revisao imutavel: prepare outra versao';
 END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER revisao_candidatura_imutavel BEFORE UPDATE ON propostas_candidatura
 FOR EACH ROW EXECUTE FUNCTION preservar_revisao_candidatura();
