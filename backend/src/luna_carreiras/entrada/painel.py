"""Comandos humanos de mesma origem, protegidos contra CSRF sem login próprio."""
import hmac
import secrets
from datetime import datetime, timezone

from fastapi.responses import JSONResponse

ORIGEM='https://homelab.local'


def sessao_humana_valida(request):
    origem=request.headers.get('origin','')
    token=request.headers.get('x-luna-csrf','')
    return origem==ORIGEM and bool(token) and hmac.compare_digest(token,request.cookies.get('luna_csrf',''))


async def atender_painel(request, repositorio, caminho):
    if caminho=='/api/sessao' and request.method=='GET':
        token=secrets.token_urlsafe(32)
        resposta=JSONResponse({'csrf':token},headers={'Cache-Control':'no-store'})
        resposta.set_cookie('luna_csrf',token,secure=True,httponly=True,samesite='strict',path='/luna-carreiras')
        return resposta
    if not sessao_humana_valida(request):
        return JSONResponse({'erro':'Origem ou sessão inválida. Recarregue o painel.'},status_code=403)
    if request.method!='POST': return JSONResponse({'erro':'Método não permitido.'},status_code=405)
    try:
        dados=await request.json()
        if not isinstance(dados,dict): raise ValueError('Informe um objeto JSON.')
        if caminho=='/api/painel/agenda':
            from luna_carreiras.entrada.fastapi_app import _datahora
            if dados.get('id'):
                from uuid import UUID
                async with repositorio.pool.acquire() as conexao:
                    vinculada=await conexao.fetchval('SELECT candidatura_id FROM compromissos WHERE id=$1',UUID(dados['id']))
                if vinculada:raise ValueError('Gerencie esta entrevista pela candidatura vinculada.')
            if dados.get('id'): resultado=await repositorio.alterar_agenda(dados['id'],dados)
            else:
                chave=str(dados.get('chave',''))
                if not chave or len(chave)>120: raise ValueError('Chave de operação ausente.')
                resultado=await repositorio.criar_compromisso(str(dados['titulo']),_datahora(dados['inicio']),_datahora(dados['fim']),'manual',chave)
        elif caminho=='/api/painel/revisar':
            resultado=await repositorio.revisar_pendencia(dados['id'],dados['acao'],dados.get('candidatura'))
        else: return JSONResponse({'erro':'Comando não permitido.'},status_code=404)
        return JSONResponse(resultado)
    except (ValueError,KeyError,TypeError):
        return JSONResponse({'erro':'Dados inválidos, conflito de horário ou revisão já processada. Atualize e confira os campos.'},status_code=400)
