"""Persistencia da Entrega 2 sobre o pool e a auditoria existentes."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from luna_carreiras.inteligencia.perfil import PerfilComprovado, CAMINHOS_PROFISSIONAIS, CAMINHO_POLITICA, normalizar
from luna_carreiras.inteligencia.pontuacao import avaliar


def identificador(texto: str) -> UUID:
    return uuid5(NAMESPACE_URL, "luna-carreiras:entrega2:" + texto)


def codificar(valor) -> str:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, default=str)


def assinatura_avaliacao(valor):
    if isinstance(valor, dict):
        return {k: assinatura_avaliacao(v) for k,v in valor.items() if k not in {'avaliada_em','verificada_em'}}
    if isinstance(valor, list):
        return [assinatura_avaliacao(v) for v in valor]
    return valor


def decodificar(valor, reserva=None):
    return json.loads(valor) if isinstance(valor, str) else valor if valor is not None else reserva


def publico(linha) -> dict:
    if linha is None:
        return {}
    resultado = {}
    for chave, valor in dict(linha).items():
        if isinstance(valor, (datetime, UUID)):
            valor = valor.isoformat() if isinstance(valor, datetime) else str(valor)
        elif isinstance(valor, Decimal):
            valor = float(valor)
        elif chave in {"metadados", "detalhes", "conteudo", "fontes", "metricas", "dados", "resultado"}:
            valor = decodificar(valor)
        resultado[chave] = valor
    return resultado


class RepositorioInteligencia:
    def __init__(self, repositorio):
        self.base = repositorio
        self.pool = repositorio.pool

    async def perfil(self) -> PerfilComprovado:
        caminhos = list((*CAMINHOS_PROFISSIONAIS, CAMINHO_POLITICA))
        async with self.pool.acquire() as banco:
            fonte = await banco.fetchrow("SELECT situacao,ultima_sincronizacao FROM fontes WHERE tipo='cerebro-drive' AND identificador LIKE 'cerebro-drive:pasta=%:amostra-v1' ORDER BY ultima_sincronizacao DESC NULLS LAST LIMIT 1")
            if not fonte or fonte["situacao"] != "ativa" or not fonte["ultima_sincronizacao"] or (datetime.now(timezone.utc) - fonte["ultima_sincronizacao"]).total_seconds() > 172800:
                raise ValueError("Cérebro sem sincronização válida recente; atualizar fontes antes da preparação.")
            linhas = await banco.fetch("""SELECT DISTINCT ON (r.caminho_origem)
                r.caminho_origem AS caminho,r.id::text AS origem_id,r.versao_origem AS versao,
                r.hash_conteudo,d.conteudo FROM documentos_cerebro d
                JOIN registros_origem r ON r.id=d.registro_origem_id
                JOIN fontes f ON f.id=r.fonte_id
                WHERE f.tipo='cerebro-drive' AND r.situacao='atual' AND r.caminho_origem=ANY($1::text[])
                ORDER BY r.caminho_origem,r.observado_em DESC""", caminhos)
        return PerfilComprovado({l["caminho"]: dict(l) for l in linhas})

    async def salvar_oportunidade(self, vaga: dict, perfil: PerfilComprovado) -> tuple[str, bool]:
        oid = identificador(vaga["url_canonica"])
        eid = identificador("empresa:" + normalizar(vaga["empresa"]))
        agora = datetime.now(timezone.utc)
        avaliacao = avaliar(vaga, perfil)
        detalhes = codificar(avaliacao)
        # A data da execucao nao cria uma avaliacao artificial nova.
        assinatura = sha256(codificar(assinatura_avaliacao(avaliacao)).encode()).hexdigest()
        async with self.pool.acquire() as banco, banco.transaction():
            existente = await banco.fetchval("SELECT id FROM oportunidades WHERE url_canonica=$1", vaga["url_canonica"])
            await banco.execute("INSERT INTO empresas(id,nome,criado_em) VALUES($1,$2,$3) ON CONFLICT(id) DO NOTHING", eid, vaga["empresa"], agora)
            await banco.execute("INSERT INTO vagas(id,empresa_id,titulo,origem,situacao,criado_em,atualizado_em) VALUES($1,$2,$3,$4,'descoberta',$5,$5) ON CONFLICT(id) DO NOTHING", oid, eid, vaga["titulo"], vaga["url_canonica"], agora)
            await banco.execute("""INSERT INTO oportunidades(id,url_canonica,fonte,empresa,titulo,descricao,cidade,modalidade,nivel,regime,
                salario_minimo,salario_maximo,unidade_salario,publicada_em,valida_ate,verificada_em,estado,hash_fonte,metadados)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19::jsonb)
                ON CONFLICT(url_canonica) DO UPDATE SET titulo=EXCLUDED.titulo,descricao=EXCLUDED.descricao,
                cidade=EXCLUDED.cidade,modalidade=EXCLUDED.modalidade,nivel=EXCLUDED.nivel,regime=EXCLUDED.regime,
                salario_minimo=EXCLUDED.salario_minimo,salario_maximo=EXCLUDED.salario_maximo,unidade_salario=EXCLUDED.unidade_salario,
                publicada_em=EXCLUDED.publicada_em,valida_ate=EXCLUDED.valida_ate,verificada_em=EXCLUDED.verificada_em,
                estado=EXCLUDED.estado,hash_fonte=EXCLUDED.hash_fonte,metadados=EXCLUDED.metadados""",
                oid,vaga["url_canonica"],vaga["fonte"],vaga["empresa"],vaga["titulo"],vaga["descricao"],vaga.get("cidade"),
                vaga.get("modalidade"),vaga.get("nivel"),vaga.get("regime"),
                Decimal(str(vaga["salario_minimo"])) if vaga.get("salario_minimo") is not None else None,
                Decimal(str(vaga["salario_maximo"])) if vaga.get("salario_maximo") is not None else None,
                vaga.get("unidade_salario"),vaga.get("publicada_em"),vaga.get("valida_ate"),vaga["verificada_em"],
                vaga["estado"],vaga["hash_fonte"],codificar(vaga["metadados"]))
            await banco.execute("INSERT INTO versoes_oportunidade(id,oportunidade_id,hash_fonte,evidencia,observada_em) VALUES($1,$2,$3,$4::jsonb,$5) ON CONFLICT(oportunidade_id,hash_fonte) DO NOTHING",
                uuid4(),oid,vaga["hash_fonte"],codificar(vaga),agora)
            await banco.execute("""INSERT INTO avaliacoes_vagas(id,vaga_id,versao_politica,justificativa,pontuacao,criado_em,detalhes,hash_avaliacao)
                VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$8) ON CONFLICT(vaga_id,hash_avaliacao) WHERE hash_avaliacao IS NOT NULL DO NOTHING""",
                uuid4(),oid,avaliacao["versao_politica"],"Matriz DEC-019 com evidências, intervalos e revisão humana.",avaliacao["minimo"],agora,detalhes,assinatura)
            await self.base._auditar_conexao(banco,"oportunidade_verificada","executor_inteligencia","leitura",f"oportunidade={oid};nova={existente is None};envios=0")
        return str(oid), existente is None

    async def listar_oportunidades(self) -> list[dict]:
        async with self.pool.acquire() as banco:
            linhas = await banco.fetch("""SELECT o.*,a.detalhes,
                (SELECT count(*) FROM candidaturas c JOIN vagas v ON v.id=c.vaga_id JOIN empresas e ON e.id=v.empresa_id
                 WHERE lower(e.nome)=lower(o.empresa) AND lower(v.titulo)=lower(o.titulo)) AS candidaturas_relacionadas
                FROM oportunidades o LEFT JOIN LATERAL
                (SELECT detalhes FROM avaliacoes_vagas WHERE vaga_id=o.id AND hash_avaliacao IS NOT NULL ORDER BY criado_em DESC LIMIT 1) a ON true
                ORDER BY (o.curadoria='priorizada') DESC,o.verificada_em DESC LIMIT 500""")
        itens = [publico(l) for l in linhas]
        itens.sort(key=lambda o: (o["curadoria"] != "priorizada", o["estado"] != "acessivel",
            bool((o.get("detalhes") or {}).get("impedimentos")),
            not (o.get('detalhes') or {}).get('regional',False),
            (o.get("detalhes") or {}).get("acesso_humano","D"),
            -(o.get("detalhes") or {}).get("minimo",0)))
        return itens

    async def oportunidade(self, oid: str) -> dict:
        async with self.pool.acquire() as banco:
            linha = await banco.fetchrow("SELECT * FROM oportunidades WHERE id=$1", UUID(oid))
            avaliacao = await banco.fetchval("SELECT detalhes FROM avaliacoes_vagas WHERE vaga_id=$1 AND hash_avaliacao IS NOT NULL ORDER BY criado_em DESC LIMIT 1",UUID(oid))
        if not linha:
            raise ValueError("Oportunidade não encontrada.")
        return {**dict(linha), "detalhes": decodificar(avaliacao,{})}

    async def curar(self, oid: str, situacao: str) -> dict:
        if situacao not in {"nova","priorizada","revisar","arquivada"}:
            raise ValueError("Curadoria inválida.")
        async with self.pool.acquire() as banco, banco.transaction():
            linha = await banco.fetchrow("UPDATE oportunidades SET curadoria=$2 WHERE id=$1 RETURNING id,curadoria",UUID(oid),situacao)
            if not linha:
                raise ValueError("Oportunidade não encontrada.")
            await self.base._auditar_conexao(banco,"curadoria_oportunidade","painel","registrada",f"oportunidade={oid};situacao={situacao};envios=0")
        return publico(linha)

    async def agendar(self, dados: dict, chave: str) -> dict:
        if not chave or len(chave)>120:
            raise ValueError("Chave idempotente obrigatória.")
        agora = datetime.now(timezone.utc)
        async with self.pool.acquire() as banco, banco.transaction():
            tarefa = await banco.fetchrow("INSERT INTO tarefas(id,tipo,chave_idempotencia,situacao,criado_em,atualizado_em) VALUES($1,'inteligencia',$2,'pendente',$3,$3) ON CONFLICT(chave_idempotencia) DO NOTHING RETURNING id",uuid4(),chave,agora)
            criada = tarefa is not None
            if tarefa:
                await banco.execute("INSERT INTO comandos_inteligencia(tarefa_id,dados) VALUES($1,$2::jsonb)",tarefa["id"],codificar(dados))
                await self.base._auditar_conexao(banco,"preparacao_agendada","painel","aceita",f"tarefa={tarefa['id']};acao={dados['acao']};envios=0")
            else:
                tarefa = await banco.fetchrow("SELECT t.id,c.dados FROM tarefas t JOIN comandos_inteligencia c ON c.tarefa_id=t.id WHERE t.chave_idempotencia=$1",chave)
                if not tarefa or decodificar(tarefa["dados"]) != dados:
                    raise ValueError("Chave já usada para outro conteúdo.")
        return {"id":str(tarefa["id"]),"criada":criada,"situacao":"agendada"}

    async def comando(self, tid: str) -> dict:
        async with self.pool.acquire() as banco:
            linha = await banco.fetchrow("SELECT t.id,t.situacao,t.tentativas,t.erro_sanitizado,c.dados,c.resultado FROM tarefas t JOIN comandos_inteligencia c ON c.tarefa_id=t.id WHERE t.id=$1",UUID(tid))
        if not linha:
            raise ValueError("Tarefa não encontrada.")
        return publico(linha)

    async def resultado(self, tid: str, resultado: dict) -> None:
        async with self.pool.acquire() as banco:
            await banco.execute("UPDATE comandos_inteligencia SET resultado=$2::jsonb,atualizado_em=now() WHERE tarefa_id=$1",UUID(tid),codificar(resultado))

    async def salvar_preparacao(self, oid: str, tid: str, tipo: str, conteudo: dict, fontes: list,
                                html: str | None = None, pdf: bytes | None = None) -> str:
        async with self.pool.acquire() as banco, banco.transaction():
            # Serializa versoes da mesma oportunidade; retry de tarefa nao duplica.
            await banco.execute("SELECT id FROM oportunidades WHERE id=$1 FOR UPDATE",UUID(oid))
            existente = await banco.fetchval("SELECT id FROM preparacoes WHERE tarefa_id=$1 AND tipo=$2",UUID(tid),tipo)
            if existente:
                return str(existente)
            versao = await banco.fetchval("SELECT coalesce(max(versao),0)+1 FROM preparacoes WHERE oportunidade_id=$1 AND tipo=$2",UUID(oid),tipo)
            pid=uuid4()
            await banco.execute("INSERT INTO preparacoes(id,oportunidade_id,tarefa_id,tipo,versao,conteudo,fontes,html,pdf,hash_artefato) VALUES($1,$2,$3,$4,$5,$6::jsonb,$7::jsonb,$8,$9,$10)",
                pid,UUID(oid),UUID(tid),tipo,versao,codificar(conteudo),codificar(fontes),html,pdf,sha256(pdf or codificar(conteudo).encode()).hexdigest())
            await self.base._auditar_conexao(banco,"preparacao_criada","executor_inteligencia","revisao_humana",f"preparacao={pid};tipo={tipo};versao={versao};envios=0")
        return str(pid)

    async def listar_preparacoes(self) -> list[dict]:
        async with self.pool.acquire() as banco:
            linhas=await banco.fetch("SELECT p.id,p.oportunidade_id,p.tipo,p.versao,p.situacao,p.conteudo,p.fontes,p.hash_artefato,p.criado_em,p.revisado_em,o.empresa,o.titulo FROM preparacoes p JOIN oportunidades o ON o.id=p.oportunidade_id ORDER BY p.criado_em DESC LIMIT 100")
        return [publico(l) for l in linhas]

    async def preparacao(self, pid: str) -> dict:
        async with self.pool.acquire() as banco:
            linha=await banco.fetchrow("SELECT * FROM preparacoes WHERE id=$1",UUID(pid))
        if not linha:
            raise ValueError("Preparação não encontrada.")
        return publico(linha)

    async def revisar_preparacao(self, pid: str) -> dict:
        async with self.pool.acquire() as banco,banco.transaction():
            linha=await banco.fetchrow("UPDATE preparacoes SET situacao='revisada_pelo_usuario',revisado_em=now() WHERE id=$1 RETURNING id,situacao,revisado_em",UUID(pid))
            if not linha:
                raise ValueError("Preparação não encontrada.")
            await self.base._auditar_conexao(banco,"preparacao_revisada","painel","sem_envio",f"preparacao={pid};envios=0")
        return publico(linha)

    async def estilo(self, novo: str | None = None) -> str:
        async with self.pool.acquire() as banco,banco.transaction():
            if novo is not None:
                if novo not in {"natural","objetivo","detalhado"}:
                    raise ValueError("Preferência de estilo inválida.")
                await banco.execute("INSERT INTO preferencias_preparacao(id,estilo) VALUES('pessoal',$1) ON CONFLICT(id) DO UPDATE SET estilo=EXCLUDED.estilo,atualizado_em=now()",novo)
                await self.base._auditar_conexao(banco,"preferencia_estilo","painel","registrada","Preferência não factual; fontes profissionais inalteradas.")
            return await banco.fetchval("SELECT estilo FROM preferencias_preparacao WHERE id='pessoal'") or "natural"
