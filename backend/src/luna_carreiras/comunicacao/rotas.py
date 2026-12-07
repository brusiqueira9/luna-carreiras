"""Rotas privadas sob as mesmas proteções de origem/CSRF da aplicação."""
import json
from urllib.parse import parse_qs
from fastapi.responses import JSONResponse,Response
from uuid import UUID
from luna_carreiras.entrada.painel import sessao_humana_valida
from luna_carreiras.comunicacao.repositorio import Comunicacao

async def atender(request,base,caminho):
    r=Comunicacao(base)
    try:
        if request.method=='GET' and caminho=='/api/inteligencia/comunicacao':
            q=request.query_params
            if q.get('teste_pdf'):
                async with r.pool.acquire() as b:pdf=await b.fetchval('SELECT anexo FROM testes_envio_zoho WHERE id=$1',UUID(q['teste_pdf']))
                if not pdf:raise ValueError('PDF técnico não encontrado.')
                return Response(bytes(pdf),media_type='application/pdf',headers={'Cache-Control':'no-store','Content-Disposition':'attachment; filename="Luna Carreiras - Teste Zoho.pdf"','X-Content-Type-Options':'nosniff'})
            return JSONResponse(await r.listar(q.get('oportunidade_id',''),q.get('ensaio','')))
        if request.method!='POST':return JSONResponse({'erro':'Método não permitido.'},status_code=405)
        if not sessao_humana_valida(request):return JSONResponse({'erro':'Sessão ou origem inválida.'},status_code=403)
        corpo=await request.body()
        if len(corpo)>12000:return JSONResponse({'erro':'Comando acima do limite.'},status_code=413)
        d=json.loads(corpo)
        if not isinstance(d,dict):raise ValueError('Comando inválido.')
        acao=caminho.rsplit('/',1)[-1]
        if acao=='preparar':resultado=await r.preparar(d)
        elif acao=='confirmar':resultado=await r.confirmar(str(d['id']),d)
        elif acao=='cancelar':resultado=await r.cancelar(str(d['id']))
        else:return JSONResponse({'erro':'Ação indisponível.'},status_code=404)
        return JSONResponse(resultado,headers={'Cache-Control':'no-store'})
    except (ValueError,KeyError,TypeError):
        return JSONResponse({'erro':'Revisão bloqueada, expirada ou modificada. Confira os dados e o histórico; nenhuma nova autorização foi criada.'},status_code=409)
