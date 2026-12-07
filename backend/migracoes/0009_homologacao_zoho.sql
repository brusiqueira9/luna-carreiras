-- Envio técnico para a própria conta. Não cria candidatura nem altera dados profissionais.
CREATE TABLE IF NOT EXISTS testes_envio_zoho (
 id uuid PRIMARY KEY, conteudo jsonb NOT NULL, anexo bytea NOT NULL,
 resumo_sha256 text NOT NULL UNIQUE,
 situacao text NOT NULL DEFAULT 'revisao' CHECK(situacao IN
  ('revisao','aprovado','executando','aceito','incerto','falha_antes_envio','recusado','expirado')),
 criado_em timestamptz NOT NULL DEFAULT now(), aprovado_em timestamptz,
 expira_em timestamptz, iniciado_em timestamptz, requisicao_em timestamptz,
 concluido_em timestamptz, recibo jsonb, erro text
);
CREATE OR REPLACE FUNCTION preservar_teste_envio_zoho() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF ROW(NEW.conteudo,NEW.anexo,NEW.resumo_sha256,NEW.id,NEW.criado_em)
 IS DISTINCT FROM ROW(OLD.conteudo,OLD.anexo,OLD.resumo_sha256,OLD.id,OLD.criado_em) THEN
  RAISE EXCEPTION 'Teste imutavel: outro conteudo exige outra revisao';
 END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER teste_envio_zoho_imutavel BEFORE UPDATE ON testes_envio_zoho
 FOR EACH ROW EXECUTE FUNCTION preservar_teste_envio_zoho();
