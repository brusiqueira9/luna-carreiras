"""Entrada HTTP de produção ligada ao PostgreSQL real."""

from __future__ import annotations

import json
import hashlib
import hmac
import os
import secrets
import time
import asyncio
from contextlib import suppress
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from luna_carreiras.adaptadores.postgres import RepositorioPostgres
from luna_carreiras.entrada.api import AplicacaoHttp, Requisicao, VerificadorHmac

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
except ModuleNotFoundError as erro:  # pragma: no cover - depende da imagem
    raise RuntimeError("Instale as dependências declaradas no pyproject.toml.") from erro


def _datahora(valor: Any) -> datetime:
    if not isinstance(valor, str):
        raise ValueError("data/hora ausente")
    resultado = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    if resultado.tzinfo is None:
        resultado = resultado.replace(tzinfo=timezone.utc)
    return resultado


def _json(corpo: bytes) -> dict[str, Any]:
    if not corpo:
        return {}
    valor = json.loads(corpo.decode("utf-8"))
    if not isinstance(valor, dict):
        raise ValueError("o corpo deve ser um objeto JSON")
    return valor


@asynccontextmanager
async def ciclo_vida(app: FastAPI):
    repositorio = await RepositorioPostgres.criar_de_ambiente()
    app.state.repositorio = repositorio
    from luna_carreiras.acompanhamento.automacao import acompanhar
    app.state.acompanhamento = {'situacao':'iniciando'}
    acompanhamento = asyncio.create_task(acompanhar(repositorio, app.state.acompanhamento))
    try:
        yield
    finally:
        acompanhamento.cancel()
        with suppress(asyncio.CancelledError):
            await acompanhamento
        await repositorio.fechar()


app = FastAPI(title="Luna Carreiras", version="0.3.0", lifespan=ciclo_vida)
_caminho_assinatura = os.getenv("LUNA_ASSINATURA_INTERNA_ARQUIVO", "/run/secrets/luna_assinatura")
with open(_caminho_assinatura, encoding="utf-8") as arquivo_segredo:
    _segredo = arquivo_segredo.read().strip()
verificador = VerificadorHmac(_segredo)


async def _resposta_assinatura(requisicao: Requisicao) -> JSONResponse:
    """Emite uma assinatura de uso único para o workflow n8n confiável.

    O segredo chega ao n8n somente por uma credencial protegida pela própria
    instância. A resposta contém apenas timestamp, nonce e assinatura; nunca
    devolve o segredo.
    """
    chave = VerificadorHmac._cabecalho(requisicao, "X-Luna-Signer-Key")
    if not hmac.compare_digest(chave, _segredo):
        return JSONResponse({"erro": "assinador_interno_invalido"}, status_code=401)
    try:
        _json(requisicao.corpo)
    except (TypeError, ValueError, json.JSONDecodeError) as erro:
        return JSONResponse({"erro": AplicacaoHttp.sanitizar_erro(erro)}, status_code=400)
    timestamp = str(int(time.time()))
    nonce = secrets.token_urlsafe(24)
    assinatura = hmac.new(
        _segredo.encode("utf-8"),
        b".".join((timestamp.encode("utf-8"), nonce.encode("utf-8"), requisicao.corpo)),
        hashlib.sha256,
    ).hexdigest()
    return JSONResponse(
        {"timestamp": timestamp, "nonce": nonce, "signature": assinatura},
        status_code=200,
    )


async def _resposta_leitura(repositorio: RepositorioPostgres, caminho: str) -> JSONResponse:
    if caminho == "/api/saude":
        try:
            operacional = await repositorio.ping()
        except Exception:
            operacional = False
        return JSONResponse(
            {"situacao": "operacional" if operacional else "degradada", "fontes": "somente_leitura"},
            status_code=200 if operacional else 503,
        )
    if caminho == "/api/painel/resumo":
        return JSONResponse(await repositorio.resumo())
    if caminho == "/api/candidaturas":
        return JSONResponse({"itens": await repositorio.listar_candidaturas()})
    if caminho == "/api/processos-seletivos":
        return JSONResponse({"itens": await repositorio.listar_processos()})
    if caminho == "/api/comunicacoes":
        return JSONResponse({"itens": await repositorio.listar_comunicacoes()})
    if caminho == "/api/cerebro/situacao":
        return JSONResponse(await repositorio.situacao_cerebro())
    if caminho == "/api/tarefas":
        return JSONResponse({"itens": await repositorio.listar_tarefas()})
    if caminho == "/api/pendencias":
        return JSONResponse({"itens": await repositorio.listar_pendencias()})
    if caminho == "/api/auditoria":
        return JSONResponse({"itens": await repositorio.listar_auditoria()})
    if caminho == "/api/agenda":
        return JSONResponse({"itens": await repositorio.listar_agenda()})
    if caminho == '/api/operacao':
        return JSONResponse(await repositorio.estado_operacional())
    if caminho == '/api/lembretes':
        return JSONResponse({'itens':await repositorio.listar_lembretes()})
    if caminho == '/api/revisoes':
        return JSONResponse({'itens':await repositorio.listar_revisoes()})
    return JSONResponse({"erro": "rota_nao_encontrada"}, status_code=404)


async def _resposta_interna(
    repositorio: RepositorioPostgres,
    caminho: str,
    requisicao: Requisicao,
) -> JSONResponse:
    if not verificador.verificar(requisicao):
        return JSONResponse({"erro": "autenticacao_interna_invalida"}, status_code=401)
    timestamp = int(VerificadorHmac._cabecalho(requisicao, "X-Luna-Timestamp"))
    nonce = VerificadorHmac._cabecalho(requisicao, "X-Luna-Nonce")
    if not await repositorio.registrar_nonce(nonce, timestamp):
        return JSONResponse({"erro": "replay_detectado"}, status_code=401)

    chave = VerificadorHmac._cabecalho(requisicao, "X-Luna-Idempotency-Key").strip()
    if not chave or len(chave) > 200:
        return JSONResponse({"erro": "chave_idempotencia_obrigatoria"}, status_code=400)
    try:
        dados = _json(requisicao.corpo)
        if caminho == "/api/interno/sincronizar":
            tarefa, criada = await repositorio.agendar_tarefa("sincronizar", chave)
            return JSONResponse(
                {"situacao": "tarefa_agendada" if criada else "tarefa_ja_agendada", "idempotente": True, **tarefa},
                status_code=202 if criada else 200,
            )
        if caminho == "/api/interno/agenda":
            compromisso = await repositorio.criar_compromisso(
                str(dados["titulo"]),
                _datahora(dados["inicio"]),
                _datahora(dados["fim"]),
                str(dados.get("convite", "proposta")),
                chave,
            )
            return JSONResponse({"situacao": "compromisso_criado", **compromisso}, status_code=201)
        if caminho == "/api/interno/pendencias":
            pendencia = await repositorio.criar_pendencia(
                str(dados["tipo"]),
                str(dados["descricao"]),
                tuple(dados["origem"]) if dados.get("origem") else None,
            )
            return JSONResponse({"situacao": "pendencia_criada", **pendencia}, status_code=201)
        if caminho == "/api/interno/candidaturas":
            candidatura = await repositorio.criar_candidatura(
                str(dados["empresa"]),
                str(dados["vaga"]),
                str(dados.get("situacao", "descoberta")),
                str(dados.get("evidencias", "")),
                chave,
            )
            return JSONResponse({"situacao": "candidatura_consolidada", **candidatura}, status_code=201)
        return JSONResponse({"erro": "operacao_interna_nao_reconhecida"}, status_code=404)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as erro:
        return JSONResponse({"erro": AplicacaoHttp.sanitizar_erro(erro)}, status_code=400)


from luna_carreiras.entrevista.rotas import registrar as registrar_entrevista
registrar_entrevista(app)


@app.api_route("/{caminho:path}", methods=["GET", "POST", "PATCH", "DELETE"])
async def atender(request: Request, caminho: str):
    repositorio: RepositorioPostgres = request.app.state.repositorio
    caminho_completo = "/" + caminho
    if caminho_completo.startswith(('/api/ponte-agente_local/','/api/painel/ponte-agente_local/')):
        from luna_carreiras.ponte_agente_local import atender as atender_ponte_agente_local
        return await atender_ponte_agente_local(request, repositorio, caminho_completo)
    if caminho_completo.startswith(('/api/acompanhamento','/api/painel/acompanhamento')) or caminho_completo in {'/api/candidaturas','/api/processos-seletivos','/api/agenda','/api/painel/resumo'}:
        from luna_carreiras.acompanhamento.rotas import atender as atender_acompanhamento
        return await atender_acompanhamento(request, repositorio, caminho_completo)
    if caminho_completo == '/api/estrategia':
        from luna_carreiras.estrategia.rotas import atender as atender_estrategia
        return await atender_estrategia(request, repositorio)
    if caminho_completo.startswith(('/api/inteligencia/','/api/painel/inteligencia/')):
        from luna_carreiras.inteligencia.rotas import atender_inteligencia
        return await atender_inteligencia(request,repositorio,caminho_completo)
    if caminho_completo=='/api/sessao' or caminho_completo in {'/api/painel/agenda','/api/painel/revisar'}:
        from luna_carreiras.entrada.painel import atender_painel
        return await atender_painel(request,repositorio,caminho_completo)
    corpo = await request.body()
    requisicao = Requisicao(
        metodo=request.method,
        caminho=caminho_completo,
        corpo=corpo,
        cabecalhos=dict(request.headers.items()),
    )
    if request.method == "GET":
        return await _resposta_leitura(repositorio, caminho_completo)
    if request.method == "POST" and caminho_completo == "/api/interno/assinar":
        return await _resposta_assinatura(requisicao)
    if caminho_completo.startswith("/api/interno/"):
        return await _resposta_interna(repositorio, caminho_completo, requisicao)
    return JSONResponse({"erro": "operacao_nao_permitida_na_entrega_1"}, status_code=405)
