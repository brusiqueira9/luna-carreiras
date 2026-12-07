"""Leitura e comandos humanos com a proteção CSRF existente."""
from datetime import datetime,timezone
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse,Response
from luna_carreiras.entrada.painel import sessao_humana_valida
from .repositorio import RepositorioAcompanhamento
from .leituras import listar,agenda
from .erros import ErroAcompanhamento

CAMPOS={'acao','chave','candidatura_id','revisao','tipo','data_fato','descricao','percepcao','retorno_recebido',
    'proximo_passo','responsavel_acao','prazo_acao','evento_id','remetente','protocolo','mensagem_id','empresa','vaga','id','titulo',
    'inicio','fim','etapa','modalidade','local','participantes','compromisso_id','tipo_compromisso','origem','evidencia'}

async def atender(request,base,caminho):
    r=RepositorioAcompanhamento(base)
    try:
        if request.method=='GET':
            if caminho=='/api/acompanhamento/preparacao':
                from .preparacao import consultar
                resultado=await consultar(base,request.query_params['candidatura_id'])
            elif caminho=='/api/acompanhamento':
                if set(request.query_params)!={'candidatura_id'}:raise ValueError('Informe uma candidatura.')
                resultado=await r.consultar(request.query_params['candidatura_id'])
                resultado['automacao']=getattr(request.app.state,'acompanhamento',{'situacao':'iniciando'})
            elif caminho=='/api/acompanhamento/pendencias':resultado={'itens':await r.pendencias()}
            elif caminho in ('/api/candidaturas','/api/processos-seletivos'):
                d=await listar(base);resultado={'itens':d['candidaturas' if caminho=='/api/candidaturas' else 'processos']}
            elif caminho=='/api/agenda':resultado={'itens':await agenda(base)}
            elif caminho=='/api/painel/resumo':
                resultado=await base.resumo()
                d=await listar(base)
                resultado['entrevistas']=[a['titulo'] for a in await agenda(base) if a['situacao'] not in ('cancelado','realizado') and datetime.fromisoformat(a['fim'])>=datetime.now(timezone.utc)][:10]
                resultado['prioridades']=[c['vaga'] for c in d['candidaturas'] if c.get('processo') not in ('negativa','congelada','contratada','desistencia','encerrada') and c['situacao'] in ('confirmada','em_revisao','pendente')][:10]
            else:return JSONResponse({'erro':'Rota não encontrada.'},status_code=404)
        elif request.method=='POST' and caminho=='/api/painel/acompanhamento/curriculo-manual':
            if not sessao_humana_valida(request):return JSONResponse({'erro':'Origem ou sessão inválida.'},status_code=403)
            pdf=await request.body()
            if len(pdf)>10*1024*1024:raise ErroAcompanhamento('O currículo PDF deve ter no máximo 10 MB.')
            if request.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/pdf':
                raise ErroAcompanhamento('Anexe um arquivo PDF válido.')
            resultado=await r.anexar_curriculo_manual(request.query_params['candidatura_id'],pdf)
            return JSONResponse(resultado,headers={'Cache-Control':'no-store'})
        elif request.method=='POST' and caminho.startswith('/api/painel/acompanhamento'):
            if not sessao_humana_valida(request):return JSONResponse({'erro':'Origem ou sessão inválida.'},status_code=403)
            if len(await request.body())>24000:raise ValueError('Atualização acima do tamanho permitido.')
            d=await request.json()
            if not isinstance(d,dict) or set(d)-CAMPOS:raise ValueError('Campos inválidos.')
            if caminho=='/api/painel/acompanhamento/curriculo.pdf':
                if set(d)!={'candidatura_id'}:raise ValueError('Informe a candidatura para abrir o currículo.')
                pdf=await r.curriculo_pdf(d['candidatura_id'])
                return Response(pdf,media_type='application/pdf',headers={
                    'Content-Disposition':'inline; filename="curriculo-enviado.pdf"',
                    'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
            if caminho=='/api/painel/acompanhamento':resultado=await (r.editar_cadastro(d) if d.get('acao')=='editar_cadastro' else r.comandar(d))
            elif caminho=='/api/painel/acompanhamento/cadastrar':resultado=await r.cadastrar(d)
            elif caminho=='/api/painel/acompanhamento/entrevista':resultado=await r.entrevista(d)
            else:return JSONResponse({'erro':'Rota não encontrada.'},status_code=404)
            if d.get('acao') in ('associar','referencia','desfazer'):
                from .automacao import processar
                try:
                    await processar(base)
                except Exception as erro:
                    request.app.state.acompanhamento={'situacao':'indisponivel','classe':type(erro).__name__}
                    resultado['verificacao_automatica']='pendente'
        else:return JSONResponse({'erro':'Método não permitido.'},status_code=405)
        return JSONResponse(jsonable_encoder(resultado),headers={'Cache-Control':'no-store'})
    except ErroAcompanhamento as erro:
        return JSONResponse({'erro':str(erro)},status_code=400)
    except (ValueError,KeyError,TypeError):
        return JSONResponse({'erro':'Confira os campos e atualize os dados: pode haver conflito de horário, associação ou versão.'},status_code=400)
