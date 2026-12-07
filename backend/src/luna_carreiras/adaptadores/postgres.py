from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from luna_carreiras.dominio.modelos import ItemFonte
from luna_carreiras.observabilidade.sanitizacao import sanitizar_log
from luna_carreiras.adaptadores.operacao import OperacaoPostgres

try:  # asyncpg só existe dentro das imagens de produção.
    import asyncpg
except ModuleNotFoundError:  # pragma: no cover - ambiente local mínimo
    asyncpg = None  # type: ignore[assignment]


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _fonte_id(fonte: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"luna-carreiras:fonte:{fonte}")


def _entidade_id(chave: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"luna-carreiras:{chave}")


def _iso(valor: Any) -> Any:
    return valor.isoformat() if isinstance(valor, datetime) else valor


@dataclass(frozen=True, slots=True)
class ResultadoImportacaoPostgres:
    fonte: str
    lote_id: str
    total: int
    novos: int
    atualizados: int
    inalterados: int
    ausentes: int
    pendencias: int
    cursor: str | None


class RepositorioPostgres(OperacaoPostgres):
    """Repositório de produção; toda mutação é transacional e auditável."""

    def __init__(self, pool: Any):
        self.pool = pool

    @classmethod
    async def criar_de_ambiente(cls) -> "RepositorioPostgres":
        if asyncpg is None:  # pragma: no cover - falha explícita fora da imagem
            raise RuntimeError("asyncpg não está instalado no ambiente de execução.")
        caminho = Path(os.getenv("LUNA_BANCO_SENHA_ARQUIVO", "/run/secrets/postgres_password"))
        senha = caminho.read_text(encoding="utf-8").strip()
        pool = await asyncpg.create_pool(
            host=os.getenv("LUNA_BANCO_HOST", "postgres"),
            port=int(os.getenv("LUNA_BANCO_PORTA", "5432")),
            database=os.getenv("LUNA_BANCO_NOME", "luna_carreiras"),
            user=os.getenv("LUNA_BANCO_USUARIO", "luna_carreiras"),
            password=senha,
            min_size=1,
            max_size=int(os.getenv("LUNA_BANCO_POOL_MAX", "5")),
            command_timeout=10,
        )
        return cls(pool)

    async def fechar(self) -> None:
        await self.pool.close()

    async def ping(self) -> bool:
        async with self.pool.acquire() as conexao:
            return await conexao.fetchval("SELECT 1") == 1

    async def resumo(self) -> dict[str, Any]:
        async with self.pool.acquire() as conexao:
            prioridades = await conexao.fetch(
                """
                SELECT COALESCE(v.titulo, 'Candidatura sem vaga') AS titulo
                FROM candidaturas c
                LEFT JOIN vagas v ON v.id = c.vaga_id
                LEFT JOIN processos_seletivos p ON p.candidatura_id=c.id
                WHERE c.situacao IN ('em_revisao', 'pendente', 'confirmada')
                  AND COALESCE(p.situacao,'aguardando') NOT IN ('negativa','congelada')
                ORDER BY (p.situacao='etapa') DESC NULLS LAST,c.atualizado_em DESC
                LIMIT 10
                """
            )
            entrevistas = await conexao.fetch(
                """
                SELECT titulo FROM compromissos
                WHERE situacao <> 'cancelado' AND inicio >= now()
                ORDER BY inicio LIMIT 10
                """
            )
            mensagens = await conexao.fetchval(
                "SELECT count(*) FROM mensagens WHERE situacao = 'relevante'"
            )
            pendencias = await conexao.fetchval(
                "SELECT count(*) FROM pendencias WHERE situacao = 'aberta'"
            )
            tarefas = await conexao.fetchval(
                """SELECT count(*)
                   FROM tarefas t
                   LEFT JOIN comandos_inteligencia ci ON ci.tarefa_id=t.id
                   WHERE t.situacao NOT IN ('concluida', 'cancelada')
                     AND NOT (t.situacao='falha' AND ci.dados->>'acao'='descobrir')"""
            )
        return {
            "prioridades": [row["titulo"] for row in prioridades],
            "entrevistas": [row["titulo"] for row in entrevistas],
            "mensagens_importantes": int(mensagens or 0),
            "pendencias": int(pendencias or 0),
            "tarefas": int(tarefas or 0),
        }

    async def listar_candidaturas(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT c.id::text AS id, c.situacao, c.evidencias,
                   v.titulo AS vaga, e.nome AS empresa, p.situacao AS processo,
                   c.criado_em, c.atualizado_em
            FROM candidaturas c
            LEFT JOIN vagas v ON v.id = c.vaga_id
            LEFT JOIN empresas e ON e.id = v.empresa_id
            LEFT JOIN processos_seletivos p ON p.candidatura_id=c.id
            ORDER BY c.atualizado_em DESC
            """
        )

    async def listar_processos(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT p.id::text AS id, p.situacao, p.etapa,
                   p.criado_em, p.atualizado_em,
                   c.id::text AS candidatura_id
            FROM processos_seletivos p
            LEFT JOIN candidaturas c ON c.id = p.candidatura_id
            ORDER BY p.atualizado_em DESC
            """
        )

    async def listar_comunicacoes(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT m.id::text AS id, m.assunto, m.remetente, m.situacao, m.criado_em,m.conteudo,
                ARRAY(SELECT DISTINCT v.entidade_id::text FROM vinculos_registros v
                    JOIN registros_origem rv ON rv.id=v.registro_origem_id
                    WHERE rv.fonte_id=r.fonte_id AND rv.identificador_externo=r.identificador_externo
                    AND v.tipo_entidade='candidatura' AND v.confianca='confirmada_pelo_usuario') AS candidaturas_ids,
                a.situacao AS acompanhamento_situacao,a.motivo AS motivo_acompanhamento
            FROM mensagens m JOIN registros_origem r ON r.id=m.registro_origem_id
            LEFT JOIN mensagens_acompanhamento a ON a.mensagem_id=m.id
            WHERE m.situacao <> 'descartada'
            ORDER BY m.criado_em DESC LIMIT 300
            """
        )

    async def listar_tarefas(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT t.id::text AS id, t.tipo, t.chave_idempotencia, t.situacao,
                   t.tentativas, t.lease_ate, t.erro_sanitizado, t.criado_em, t.atualizado_em,
                   ci.dados->>'acao' AS acao
            FROM tarefas t
            LEFT JOIN comandos_inteligencia ci ON ci.tarefa_id=t.id
            WHERE NOT (t.situacao='falha' AND ci.dados->>'acao'='descobrir')
            ORDER BY t.criado_em DESC
            """
        )

    async def listar_pendencias(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT p.id::text AS id, p.tipo,
                COALESCE((SELECT m.assunto || ' · ' || m.remetente FROM mensagens m
                    JOIN registros_origem r ON r.id=m.registro_origem_id
                    WHERE 'zoho-mail|'||r.identificador_externo=p.origem ORDER BY m.criado_em DESC LIMIT 1),p.descricao) AS descricao,
                p.situacao,p.origem,p.criado_em,p.resolvido_em
            FROM pendencias p WHERE p.situacao = 'aberta' ORDER BY p.criado_em DESC
            """
        )

    async def listar_auditoria(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT id::text AS id, evento, ator, resultado, detalhe_sanitizado, criado_em
            FROM eventos_auditoria ORDER BY criado_em DESC LIMIT 200
            """
        )

    async def listar_agenda(self) -> list[dict[str, Any]]:
        return await self._listar(
            """
            SELECT id::text AS id, titulo, inicio, fim, situacao, convite, criado_em
            FROM compromissos ORDER BY inicio
            """
        )

    async def situacao_cerebro(self) -> dict[str, Any]:
        async with self.pool.acquire() as conexao:
            fonte = await conexao.fetchrow(
                """
                SELECT identificador, situacao, cursor_sincronizacao, ultima_sincronizacao
                FROM fontes WHERE tipo = 'cerebro-drive'
                ORDER BY ultima_sincronizacao DESC NULLS LAST LIMIT 1
                """
            )
        if fonte is None:
            return {"situacao": "aguardando_configuracao_somente_leitura"}
        return {
            "situacao": fonte["situacao"],
            "identificador": fonte["identificador"],
            "cursor": fonte["cursor_sincronizacao"],
            "ultima_sincronizacao": _iso(fonte["ultima_sincronizacao"]),
        }

    async def cursor_fonte(self, tipo: str, identificador: str) -> str | None:
        async with self.pool.acquire() as conexao:
            return await conexao.fetchval(
                "SELECT cursor_sincronizacao FROM fontes WHERE tipo=$1 AND identificador=$2",
                tipo,
                identificador,
            )

    async def agendar_tarefa(self, tipo: str, chave_idempotencia: str) -> tuple[dict[str, Any], bool]:
        agora = _agora()
        identificador = uuid4()
        async with self.pool.acquire() as conexao, conexao.transaction():
            inserida = await conexao.fetchrow(
                """
                INSERT INTO tarefas (id, tipo, chave_idempotencia, situacao, criado_em, atualizado_em)
                VALUES ($1, $2, $3, 'pendente', $4, $4)
                ON CONFLICT (chave_idempotencia) DO NOTHING
                RETURNING id::text AS id, tipo, situacao
                """,
                identificador,
                tipo,
                chave_idempotencia,
                agora,
            )
            if inserida is None:
                existente = await conexao.fetchrow(
                    "SELECT id::text AS id, tipo, situacao FROM tarefas WHERE chave_idempotencia=$1",
                    chave_idempotencia,
                )
                if existente["tipo"] != tipo:
                    raise ValueError("chave de idempotência já usada por outro tipo")
                return dict(existente), False
            await self._auditar_conexao(
                conexao, "tarefa_agendada", "api_interna", "aceita", f"tipo={tipo}"
            )
        return {"id": str(identificador), "tipo": tipo, "situacao": "pendente"}, True

    async def registrar_nonce(self, nonce: str, timestamp: int, validade_segundos: int = 300) -> bool:
        agora = _agora()
        expira = datetime.fromtimestamp(timestamp + validade_segundos, tz=timezone.utc)
        async with self.pool.acquire() as conexao:
            async with conexao.transaction():
                await conexao.execute("DELETE FROM hmac_nonces WHERE expira_em < $1", agora)
                inserido = await conexao.fetchval(
                    """
                    INSERT INTO hmac_nonces (nonce, recebido_em, expira_em)
                    VALUES ($1, $2, $3) ON CONFLICT (nonce) DO NOTHING RETURNING nonce
                    """,
                    nonce,
                    agora,
                    expira,
                )
        return inserido is not None

    async def criar_candidatura(
        self,
        empresa: str,
        vaga: str,
        situacao: str = "descoberta",
        evidencias: str = "",
        chave_idempotencia: str | None = None,
    ) -> dict[str, Any]:
        if situacao not in {"descoberta", "em_revisao", "confirmada", "pendente", "encerrada"}:
            raise ValueError("situação de candidatura inválida")
        empresa_id = _entidade_id(f"empresa:{empresa.casefold()}")
        vaga_id = _entidade_id(f"vaga:{empresa.casefold()}:{vaga.casefold()}")
        candidatura_id = _entidade_id(
            f"candidatura:{chave_idempotencia or empresa.casefold()+':'+vaga.casefold()}"
        )
        agora = _agora()
        async with self.pool.acquire() as conexao:
            async with conexao.transaction():
                await conexao.execute(
                    "INSERT INTO empresas (id, nome, criado_em) VALUES ($1, $2, $3) ON CONFLICT (id) DO NOTHING",
                    empresa_id,
                    empresa,
                    agora,
                )
                await conexao.execute(
                    """
                    INSERT INTO vagas (id, empresa_id, titulo, origem, situacao, criado_em, atualizado_em)
                    VALUES ($1, $2, $3, 'interno', 'confirmada', $4, $4)
                    ON CONFLICT (id) DO UPDATE SET titulo=EXCLUDED.titulo, atualizado_em=EXCLUDED.atualizado_em
                    """,
                    vaga_id,
                    empresa_id,
                    vaga,
                    agora,
                )
                await conexao.execute(
                    """
                    INSERT INTO candidaturas (id, vaga_id, situacao, evidencias, criado_em, atualizado_em)
                    VALUES ($1, $2, $3, $4, $5, $5)
                    ON CONFLICT (id) DO UPDATE SET situacao=EXCLUDED.situacao,
                        evidencias=EXCLUDED.evidencias, atualizado_em=EXCLUDED.atualizado_em
                    """,
                    candidatura_id,
                    vaga_id,
                    situacao,
                    evidencias,
                    agora,
                )
        return {
            "id": str(candidatura_id),
            "empresa": empresa,
            "vaga": vaga,
            "situacao": situacao,
            "evidencias": evidencias,
        }

    async def reivindicar_tarefa(self, minutos: int = 10, tipo: str | None = None) -> dict[str, Any] | None:
        agora = _agora()
        lease = agora + timedelta(minutes=minutos)
        async with self.pool.acquire() as conexao:
            async with conexao.transaction():
                tarefa = await conexao.fetchrow(
                    """
                    SELECT id, tipo, chave_idempotencia, situacao, tentativas, lease_ate, erro_sanitizado
                    FROM tarefas
                    WHERE ((situacao='pendente' AND (lease_ate IS NULL OR lease_ate <= $1))
                       OR (situacao='executando' AND lease_ate <= $1))
                      AND ($2::text IS NULL OR tipo=$2)
                    ORDER BY criado_em FOR UPDATE SKIP LOCKED LIMIT 1
                    """,
                    agora,
                    tipo,
                )
                if tarefa is None:
                    return None
                atualizada = await conexao.fetchrow(
                    """
                    UPDATE tarefas SET situacao='executando', tentativas=tentativas+1,
                           lease_ate=$2, atualizado_em=$1
                    WHERE id=$3
                    RETURNING id::text AS id, tipo, chave_idempotencia, situacao,
                              tentativas, lease_ate, erro_sanitizado
                    """,
                    agora,
                    lease,
                    tarefa["id"],
                )
                if tarefa["situacao"] == "executando":
                    await self._auditar_conexao(conexao, "tarefa_recuperada", "executor",
                        "lease_expirado", f"tarefa={tarefa['id']};tentativa={atualizada['tentativas']}")
        return {chave: _iso(valor) for chave, valor in dict(atualizada).items()}

    async def renovar_tarefa(self, identificador: str, tentativa: int, minutos: int = 10) -> bool:
        async with self.pool.acquire() as conexao:
            agora = _agora()
            resultado = await conexao.execute(
                """UPDATE tarefas SET lease_ate=$1, atualizado_em=$2
                   WHERE id=$3 AND tentativas=$4 AND situacao='executando' AND lease_ate > $2""",
                agora + timedelta(minutes=minutos), agora, UUID(identificador), tentativa,
            )
        return resultado == "UPDATE 1"

    async def concluir_tarefa(self, identificador: str, tentativa: int) -> bool:
        async with self.pool.acquire() as conexao, conexao.transaction():
            agora = _agora()
            resultado = await conexao.execute(
                """UPDATE tarefas SET situacao='concluida', lease_ate=NULL,
                       erro_sanitizado=NULL, atualizado_em=$1
                   WHERE id=$2 AND tentativas=$3 AND situacao='executando' AND lease_ate > $1""",
                agora, UUID(identificador), tentativa,
            )
            if resultado == "UPDATE 1":
                await self._auditar_conexao(conexao, "tarefa_concluida", "executor", "concluida",
                    f"tarefa={identificador};tentativa={tentativa}")
        return resultado == "UPDATE 1"

    async def falhar_tarefa(self, identificador: str, erro: str, tentativa: int) -> bool:
        detalhe = sanitizar_log(erro)
        agora = _agora()
        espera = timedelta(seconds=min(30 * 2 ** min(max(tentativa - 1, 0), 6), 1800))
        async with self.pool.acquire() as conexao, conexao.transaction():
            resultado = await conexao.execute(
                """
                UPDATE tarefas SET situacao='pendente', lease_ate=$4,
                       erro_sanitizado=$1, atualizado_em=$2 WHERE id=$3
                       AND tentativas=$5 AND situacao='executando' AND lease_ate > $2
                """,
                detalhe,
                agora,
                UUID(identificador),
                agora + espera,
                tentativa,
            )
            if resultado == "UPDATE 1":
                await self._auditar_conexao(conexao, "tarefa_falhou", "executor", "retentativa_agendada",
                    f"tarefa={identificador};tentativa={tentativa};erro={detalhe}")
        return resultado == "UPDATE 1"

    async def criar_pendencia(
        self, tipo: str, descricao: str, origem: tuple[str, str] | None = None
    ) -> dict[str, Any]:
        chave = f"pendencia:{tipo}:{origem}:{descricao}"
        identificador = _entidade_id(chave)
        agora = _agora()
        origem_texto = "|".join(origem) if origem else None
        async with self.pool.acquire() as conexao:
            await conexao.execute(
                """
                INSERT INTO pendencias (id, tipo, descricao, situacao, origem, criado_em)
                VALUES ($1, $2, $3, 'aberta', $4, $5)
                ON CONFLICT (id) DO NOTHING
                """,
                identificador,
                tipo,
                descricao,
                origem_texto,
                agora,
            )
        return {"id": str(identificador), "tipo": tipo, "descricao": descricao, "situacao": "aberta"}

    async def criar_compromisso(
        self,
        titulo: str,
        inicio: datetime,
        fim: datetime,
        convite: str = "proposta",
        chave_idempotencia: str | None = None,
    ) -> dict[str, Any]:
        if fim <= inicio:
            raise ValueError("o fim deve ser posterior ao início")
        if not titulo.strip() or len(titulo)>200:
            raise ValueError("informe um título de até 200 caracteres")
        identificador = _entidade_id(f"compromisso:{chave_idempotencia}") if chave_idempotencia else uuid4()
        agora = _agora()
        async with self.pool.acquire() as conexao:
            async with conexao.transaction():
                await conexao.execute("SELECT pg_advisory_xact_lock(7602101)")
                if chave_idempotencia:
                    existente = await conexao.fetchrow(
                        "SELECT id::text AS id, titulo, inicio, fim, situacao, convite FROM compromissos WHERE id=$1",
                        identificador,
                    )
                    if existente is not None:
                        return {chave: _iso(valor) for chave, valor in dict(existente).items()}
                conflito = await conexao.fetchval(
                    """
                    SELECT 1 FROM compromissos
                    WHERE situacao <> 'cancelado' AND inicio < $2 AND fim > $1
                    LIMIT 1
                    """,
                    inicio,
                    fim,
                )
                if conflito:
                    raise ValueError("existe outro compromisso no mesmo intervalo")
                await conexao.execute(
                    """
                    INSERT INTO compromissos (id, titulo, inicio, fim, situacao, convite, criado_em)
                    VALUES ($1, $2, $3, $4, 'confirmado', $5, $6)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    identificador,
                    titulo,
                    inicio,
                    fim,
                    convite,
                    agora,
                )
                for antecedencia in (1440, 120, 30):
                    await conexao.execute(
                        """
                        INSERT INTO lembretes (id, compromisso_id, antecedencia_minutos, instante)
                        VALUES ($1, $2, $3, $4) ON CONFLICT (compromisso_id, antecedencia_minutos) DO NOTHING
                        """,
                        uuid5(NAMESPACE_URL, f"luna-lembrete:{identificador}:{antecedencia}"),
                        identificador,
                        antecedencia,
                        inicio - timedelta(minutes=antecedencia),
                    )
                await self._auditar_conexao(conexao,'agenda_criada','painel','concluida',str(identificador))
        return {
            "id": str(identificador),
            "titulo": titulo,
            "inicio": inicio.isoformat(),
            "fim": fim.isoformat(),
            "situacao": "confirmado",
            "convite": convite,
        }

    async def cancelar_compromisso(self, identificador: str) -> None:
        async with self.pool.acquire() as conexao:
            await conexao.execute(
                "UPDATE compromissos SET situacao='cancelado' WHERE id=$1", UUID(identificador)
            )

    async def importar_itens(
        self,
        fonte: str,
        identificador_fonte: str,
        itens: Iterable[ItemFonte],
        *,
        cursor: str | None = None,
        snapshot_completo: bool = False,
    ) -> ResultadoImportacaoPostgres:
        itens = tuple(itens)
        fonte_id = _fonte_id(f"{fonte}:{identificador_fonte}")
        lote_id = uuid4()
        agora = _agora()
        contadores = {"novo": 0, "atualizado": 0, "inalterado": 0}
        pendencias = 0
        vistos: set[str] = set()
        ausentes = 0
        async with self.pool.acquire() as conexao, conexao.transaction():
            await conexao.execute(
                """
                INSERT INTO fontes (id, tipo, identificador, situacao, cursor_sincronizacao)
                VALUES ($1, $2, $3, 'ativa', NULL)
                ON CONFLICT (tipo, identificador) DO UPDATE
                SET situacao='ativa'
                """,
                fonte_id,
                fonte,
                identificador_fonte,
            )
            cursor_inicio = await conexao.fetchval(
                "SELECT cursor_sincronizacao FROM fontes WHERE id=$1", fonte_id
            )
            await conexao.execute(
                """
                INSERT INTO lotes_importacao (id, fonte_id, cursor_inicio, cursor_fim, situacao, criado_em)
                VALUES ($1, $2, $3, $4, 'iniciado', $5)
                """,
                lote_id,
                fonte_id,
                cursor_inicio,
                cursor,
                agora,
            )

        for item in itens:
            vistos.add(item.identificador)
            resultado, pendencia = await self._importar_item(fonte_id, item)
            chave_resultado = "atualizado" if resultado == "renomeado" else resultado
            contadores[chave_resultado] = contadores.get(chave_resultado, 0) + 1
            if pendencia:
                pendencias += 1

        if snapshot_completo:
            async with self.pool.acquire() as conexao:
                ausentes = int(
                    await conexao.fetchval(
                        """
                        WITH afetados AS (
                            UPDATE registros_origem SET situacao='ausente_na_fonte'
                            WHERE fonte_id=$1 AND situacao='atual'
                              AND identificador_externo <> ALL($2::text[])
                            RETURNING 1
                        ) SELECT count(*) FROM afetados
                        """,
                        fonte_id,
                        list(vistos),
                    )
                    or 0
                )

        # Os itens confirmados são deduplicáveis em uma retomada; o checkpoint só
        # avança junto do fechamento auditado, depois de todos os itens do lote.
        async with self.pool.acquire() as conexao, conexao.transaction():
            await conexao.execute(
                """
                UPDATE lotes_importacao SET situacao='concluido', total_lido=$1,
                    total_consolidado=$2, concluido_em=$3 WHERE id=$4
                """,
                len(itens),
                len(itens) - pendencias,
                _agora(),
                lote_id,
            )
            await conexao.execute(
                "UPDATE fontes SET ultima_sincronizacao=$1, cursor_sincronizacao=COALESCE($2, cursor_sincronizacao) WHERE id=$3",
                _agora(),
                cursor,
                fonte_id,
            )
            await self._auditar_conexao(
                conexao,
                "lote_importacao",
                "executor",
                "concluido",
                f"fonte={fonte};lote={lote_id};total={len(itens)};pendencias={pendencias}",
            )
        return ResultadoImportacaoPostgres(
            fonte,
            str(lote_id),
            len(itens),
            contadores.get("novo", 0),
            contadores.get("atualizado", 0),
            contadores.get("inalterado", 0),
            ausentes,
            pendencias,
            cursor,
        )

    async def _importar_item(self, fonte_id: UUID, item: ItemFonte) -> tuple[str, bool]:
        agora = item.observado_em
        versao_db = f"{item.versao}|{item.hash_conteudo[:16]}"
        async with self.pool.acquire() as conexao:
            async with conexao.transaction():
                anterior = await conexao.fetchrow(
                    """
                    SELECT id, versao_origem, hash_conteudo, caminho_origem, situacao
                    FROM registros_origem WHERE fonte_id=$1 AND identificador_externo=$2
                    ORDER BY observado_em DESC LIMIT 1
                    """,
                    fonte_id,
                    item.identificador,
                )
                if anterior and anterior["hash_conteudo"] == item.hash_conteudo and anterior["versao_origem"] == versao_db:
                    situacao = "inalterado"
                    if anterior["caminho_origem"] != item.caminho:
                        situacao = "renomeado"
                        await conexao.execute(
                            "UPDATE registros_origem SET caminho_origem=$1, observado_em=$2 WHERE id=$3",
                            item.caminho,
                            agora,
                            anterior["id"],
                        )
                    await self._persistir_mensagem(conexao, fonte_id, anterior["id"], item, situacao)
                    return situacao, False

                if anterior:
                    await conexao.execute(
                        "UPDATE registros_origem SET situacao='obsoleto' WHERE id=$1", anterior["id"]
                    )
                origem_id = uuid4()
                await conexao.execute(
                    """
                    INSERT INTO registros_origem (id, fonte_id, identificador_externo, caminho_origem,
                                                  versao_origem, hash_conteudo, situacao, observado_em)
                    VALUES ($1, $2, $3, $4, $5, $6, 'atual', $7)
                    """,
                    origem_id,
                    fonte_id,
                    item.identificador,
                    item.caminho,
                    versao_db,
                    item.hash_conteudo,
                    agora,
                )
                if item.fonte == "cerebro-drive":
                    await conexao.execute(
                        """
                        INSERT INTO documentos_cerebro (id, registro_origem_id, titulo, conteudo, criado_em, atualizado_em)
                        VALUES ($1, $2, $3, $4, $5, $5)
                        """,
                        uuid4(),
                        origem_id,
                        item.titulo,
                        item.conteudo,
                        agora,
                    )
                    from luna_carreiras.adaptadores.historico import consolidar_historico
                    await consolidar_historico(conexao,origem_id,item)
                    return ("atualizado" if anterior else "novo"), False
                if item.fonte == "zoho-mail":
                    pendente = await self._persistir_mensagem(conexao, fonte_id, origem_id, item, "novo")
                    return ("atualizado" if anterior else "novo"), pendente
                return ("atualizado" if anterior else "novo"), False

    async def _persistir_mensagem(
        self, conexao: Any, fonte_id: UUID, origem_id: UUID, item: ItemFonte, situacao_origem: str
    ) -> bool:
        if item.fonte != "zoho-mail":
            return False
        relevancia = item.metadados.get("relevancia", "ambigua")
        conteudo = None if relevancia == "nao_relevante" else item.conteudo
        situacao = "descartada" if relevancia == "nao_relevante" else "relevante"
        if relevancia not in {"relevante", "nao_relevante"}:
            situacao = "ambigua"
        await conexao.execute(
            """
            INSERT INTO mensagens (id, registro_origem_id, assunto, remetente, destinatarios, conteudo, situacao, criado_em)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (id) DO NOTHING
            """,
            _entidade_id(f"mensagem:{fonte_id}:{item.identificador}:{item.versao}:{item.hash_conteudo}"),
            origem_id,
            item.titulo,
            str(item.metadados.get("remetente", "")),
            ",".join(item.metadados.get("destinatarios", ())),
            conteudo,
            situacao,
            item.observado_em,
        )
        if situacao == "ambigua":
            await conexao.execute(
                """
                INSERT INTO pendencias (id, tipo, descricao, situacao, origem, criado_em)
                VALUES ($1, 'associacao_mensagem', 'Mensagem requer revisão humana antes da consolidação.', 'aberta', $2, $3)
                ON CONFLICT (id) DO NOTHING
                """,
                _entidade_id(f"pendencia:mensagem:{fonte_id}:{item.identificador}"),
                f"zoho-mail|{item.identificador}",
                _agora(),
            )
            return True
        return False

    async def _listar(self, consulta: str) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conexao:
            linhas = await conexao.fetch(consulta)
        return [{chave: _iso(valor) for chave, valor in dict(linha).items()} for linha in linhas]

    @staticmethod
    async def _auditar_conexao(conexao: Any, evento: str, ator: str, resultado: str, detalhe: str) -> None:
        await conexao.execute(
            """
            INSERT INTO eventos_auditoria (id, evento, ator, resultado, detalhe_sanitizado, criado_em)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            uuid4(),
            evento,
            ator,
            resultado,
            sanitizar_log(detalhe),
            _agora(),
        )
