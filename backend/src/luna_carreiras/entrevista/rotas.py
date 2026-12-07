"""Origem/CSRF próprios da Carreiras; nenhuma dependência do Home Assistant."""
import asyncio
import hmac
import json

from fastapi import WebSocket, Request
from fastapi.responses import JSONResponse
from starlette.websockets import WebSocketDisconnect
from pypdf.errors import PyPdfError

from luna_carreiras.entrada.painel import ORIGEM, sessao_humana_valida
from . import fontes, provedor
from .sessao import SessaoEntrevista

VERSAO = 'entrevista-geral-20261105-9'
_ativas = set()
_trava_fontes = asyncio.Lock()


async def metadados(request: Request):
    try:
        return JSONResponse(dict(**fontes.resumo(await asyncio.to_thread(fontes.carregar)),
                                 versao_aplicacao=VERSAO, modelo_transcricao=provedor.MODELO_TRANSCRICAO,
                                 modelo_resposta=provedor.MODELO_RESPOSTA, ferramentas=[], saida='texto'),
                            headers={'Cache-Control': 'no-store'})
    except (OSError, ValueError, AssertionError):
        return JSONResponse({'erro': 'Fontes indisponíveis. Verifique a configuração privada.'}, status_code=503)


async def atualizar_fontes(request: Request):
    if not sessao_humana_valida(request):
        return JSONResponse({'erro': 'Origem ou sessão inválida.'}, status_code=403)
    if _ativas:
        return JSONResponse({'erro': 'Interrompa a captura antes de atualizar documentos.'}, status_code=409)
    bruto = bytearray()
    async for parte in request.stream():
        bruto.extend(parte)
        if len(bruto) > 8_100_000:
            return JSONResponse({'erro': 'PDF excede 6 MB.'}, status_code=413)
    try:
        async with _trava_fontes:
            dados = json.loads(bruto)
            if dados.get('acao') == 'sincronizar':
                from .sincronizacao import solicitar
                return JSONResponse(await asyncio.to_thread(solicitar), status_code=202)
            resultado = await asyncio.to_thread(fontes.atualizar, dados)
        return JSONResponse(resultado, headers={'Cache-Control': 'no-store'})
    except (ValueError, KeyError, TypeError, OSError, PyPdfError):
        return JSONResponse({'erro': 'Não foi possível extrair o documento. Use PDF pesquisável, sem senha, até 6 MB e sem segredos.'}, status_code=400)


async def ao_vivo(socket: WebSocket):
    if socket.headers.get('origin') != ORIGEM or len(_ativas) >= 2:
        await socket.close(code=1008)
        return
    await socket.accept()
    sessao = None
    try:
        inicial = await asyncio.wait_for(socket.receive_text(), 10)
        if len(inicial) > 4000:
            raise ValueError('Autenticação inválida.')
        dados = json.loads(inicial)
        token = str(dados.get('csrf', ''))
        if not token or not hmac.compare_digest(token, socket.cookies.get('luna_csrf', '')) or len(_ativas) >= 2:
            await socket.close(code=1008)
            return
        sessao = SessaoEntrevista(socket)
        sessao.contexto = str(dados.get('contexto', ''))[:3000]
        _ativas.add(sessao.id)
        await sessao.executar()
    except WebSocketDisconnect:
        pass
    except Exception:
        # Não incluir exceções externas: URLs/cabeçalhos podem conter credenciais.
        try:
            await socket.send_json({'tipo': 'erro', 'texto': 'Sessão interrompida por falha de conexão, cota ou áudio. Confira a conexão e selecione a aba para retomar.'})
        except (RuntimeError, WebSocketDisconnect):
            pass
    finally:
        if sessao:
            _ativas.discard(sessao.id)
        try:
            await socket.close()
        except (RuntimeError, WebSocketDisconnect):
            pass


def registrar(app):
    # Inseridas antes da rota HTTP genérica; WebSocket não compartilha o agente doméstico.
    app.add_api_route('/api/entrevista/fontes', metadados, methods=['GET'])
    app.add_api_route('/api/entrevista/fontes', atualizar_fontes, methods=['POST'])
    app.add_api_websocket_route('/api/entrevista/ao-vivo', ao_vivo)
