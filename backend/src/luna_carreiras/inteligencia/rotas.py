"""Rotas aditivas privadas, com a mesma sessao humana/CSRF da Entrega1."""
from __future__ import annotations

from uuid import UUID
import json
import asyncio

from fastapi.responses import JSONResponse, Response

from luna_carreiras.entrada.painel import sessao_humana_valida
from luna_carreiras.inteligencia.fontes import FONTES
from luna_carreiras.inteligencia.repositorio import RepositorioInteligencia, publico, decodificar


async def atender_inteligencia(request, base, caminho: str):
    if caminho=='/api/inteligencia/comunicacao' or caminho.startswith('/api/painel/inteligencia/comunicacao/'):
        from luna_carreiras.comunicacao.rotas import atender
        return await atender(request,base,caminho)
    r=RepositorioInteligencia(base)
    try:
        from luna_carreiras.inteligencia import experiencia as fluxo
        if request.method=='GET':
            if caminho.startswith('/api/inteligencia/ensaios/'):
                return JSONResponse(await fluxo.ensaio(r,caminho.rsplit('/',1)[-1]))
            if caminho=='/api/inteligencia/oportunidades':
                from luna_carreiras.busca.repositorio import enriquecer_lista
                return JSONResponse({'itens':await enriquecer_lista(base,await r.listar_oportunidades())})
            if caminho=='/api/inteligencia/busca':
                from luna_carreiras.busca.repositorio import RepositorioBusca
                from fastapi.encoders import jsonable_encoder
                return JSONResponse(jsonable_encoder(await RepositorioBusca(base).estado()),headers={'Cache-Control':'no-store'})
            if caminho=='/api/inteligencia/preparacoes':
                return JSONResponse({'itens':await r.listar_preparacoes()})
            if caminho=='/api/inteligencia/estado':
                try:
                    perfil=await r.perfil()
                    profissional={'pronto':True,'documentos':len(perfil.documentos),'evidencias':len(perfil.evidencias)}
                except ValueError as erro:
                    profissional={'pronto':False,'motivo':str(erro)}
                async with r.pool.acquire() as banco:
                    modelos=await banco.fetch('SELECT id,modelo,versao_servidor,metricas,selecionado,criado_em FROM avaliacoes_ia_local ORDER BY criado_em DESC LIMIT 12')
                    coleta=await banco.fetchval("SELECT c.resultado FROM comandos_inteligencia c JOIN tarefas t ON t.id=c.tarefa_id WHERE c.dados->>'acao'='descobrir' AND c.resultado IS NOT NULL ORDER BY c.atualizado_em DESC LIMIT 1")
                    pendentes=await banco.fetch("""SELECT t.id::text,t.situacao,t.tentativas,c.dados->>'acao' AS acao
                        FROM tarefas t JOIN comandos_inteligencia c ON c.tarefa_id=t.id
                        WHERE t.situacao IN ('pendente','executando','falha')
                          AND NOT (t.situacao='falha' AND c.dados->>'acao'='descobrir')
                        ORDER BY t.criado_em DESC LIMIT 20""")
                return JSONResponse({'perfil':profissional,'fontes':FONTES,'ultima_coleta':decodificar(coleta,{}),
                    'modelos':[publico(m) for m in modelos],'tarefas':[publico(t) for t in pendentes],
                    'estilo':await r.estilo(),'envios_habilitados':False,'janela_automatica':'14h–23h · America/Sao_Paulo'})
            if caminho.startswith('/api/inteligencia/tarefas/'):
                tid=caminho.rsplit('/',1)[-1];UUID(tid)
                return JSONResponse(await r.comando(tid))
            if caminho.startswith('/api/inteligencia/preparacoes/'):
                partes=caminho.split('/')
                pid=partes[4];UUID(pid)
                p=await r.preparacao(pid)
                if caminho.endswith('/curriculo.pdf'):
                    if not p.get('pdf'):raise ValueError('PDF não disponível para esta preparação.')
                    return Response(bytes(p['pdf']),media_type='application/pdf',headers={
                        'Content-Disposition':'attachment; filename="Curriculo Ana Costa.pdf"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
                if caminho.endswith('/curriculo.html'):
                    if not p.get('html'):raise ValueError('HTML não disponível para esta preparação.')
                    return Response(p['html'],media_type='text/html',headers={'Cache-Control':'no-store',
                        'Content-Security-Policy':"sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:",
                        'X-Content-Type-Options':'nosniff'})
                p.pop('pdf',None);p.pop('html',None)
                return JSONResponse(p)
            return JSONResponse({'erro':'Rota de inteligência não encontrada.'},status_code=404)
        if request.method!='POST':
            return JSONResponse({'erro':'Método não permitido.'},status_code=405)
        if not sessao_humana_valida(request):
            return JSONResponse({'erro':'Origem ou sessão inválida. Recarregue o painel.'},status_code=403)
        if int(request.headers.get('content-length','0'))>20000:
            return JSONResponse({'erro':'Comando acima do limite.'},status_code=413)
        corpo=await request.body()
        if len(corpo)>20000:
            return JSONResponse({'erro':'Comando acima do limite.'},status_code=413)
        dados=json.loads(corpo)
        if not isinstance(dados,dict):raise ValueError('Comando precisa ser objeto JSON.')
        if caminho=='/api/painel/inteligencia/busca/configurar':
            from luna_carreiras.busca.repositorio import RepositorioBusca
            return JSONResponse(await RepositorioBusca(base).configurar({k:v for k,v in dados.items() if k!='chave'}))
        if caminho=='/api/painel/inteligencia/ensaio':
            return JSONResponse(await fluxo.criar_ensaio(r,str(dados['oportunidade_id'])),status_code=201)
        if caminho=='/api/painel/inteligencia/previa-curriculo':
            from luna_carreiras.inteligencia.preparacao import preparar_curriculo
            p=await r.preparacao(str(dados['base_id']))
            if p['tipo']!='curriculo':raise ValueError('Selecione um currículo existente.')
            vaga=await r.oportunidade(p['oportunidade_id']);perfil=await r.perfil()
            conteudo,html,_=await asyncio.to_thread(preparar_curriculo,vaga,perfil,dados['ajustes'])
            return JSONResponse({'html':html,'conteudo':conteudo,'persistido':False})
        if caminho=='/api/painel/inteligencia/descobrir':
            url=str(dados.get('url','')).strip()
            if len(url)>2000:raise ValueError('Endereço muito longo.')
            if url:
                from luna_carreiras.inteligencia.coleta import validar_url
                validar_url(url)
            else:
                from luna_carreiras.busca.repositorio import RepositorioBusca
                resultado=await RepositorioBusca(base).agendar()
                return JSONResponse(resultado,status_code=202 if resultado['criada'] else 200)
            resultado=await r.agendar({'acao':'descobrir',**({'url':url} if url else {})},str(dados.get('chave','')))
            return JSONResponse(resultado,status_code=202 if resultado['criada'] else 200)
        if caminho=='/api/painel/inteligencia/preparar':
            oid=str(dados['oportunidade_id']);UUID(oid)
            tipo=dados.get('tipo')
            if tipo not in {'curriculo','entrevista','formulario'}:raise ValueError('Tipo fora do escopo.')
            perguntas=dados.get('perguntas',[])
            if not isinstance(perguntas,list) or len(perguntas)>15 or any(not isinstance(p,str) or len(p)>1000 for p in perguntas):
                raise ValueError('Perguntas inválidas.')
            await r.oportunidade(oid)
            ajustes=dados.get('ajustes')
            if ajustes is not None:
                if tipo!='curriculo' or dados.get('ensaio'):raise ValueError('Ensaio não altera materiais reais.')
                from luna_carreiras.inteligencia.preparacao import validar_ajustes
                validar_ajustes(await r.perfil(),ajustes)
                base_material=await r.preparacao(str(dados['base_id']))
                if base_material['tipo']!='curriculo' or base_material['oportunidade_id']!=oid:raise ValueError('Base inválida.')
                if (await r.oportunidade(oid))['curadoria']!='priorizada':raise ValueError('Registre seu interesse antes de editar.')
            elif dados.get('reutilizar'):
                existente=await fluxo.reutilizar_preparacao(r,oid,tipo)
                if existente:return JSONResponse(existente)
            comando={'acao':'preparar','oportunidade_id':oid,'tipo':tipo,'perguntas':perguntas,**({'ajustes':ajustes} if ajustes is not None else {})}
            chave=fluxo.chave_preparacao(oid,tipo,ajustes) if dados.get('reutilizar') or ajustes is not None else str(dados.get('chave',''))
            resultado=await r.agendar(comando,chave)
            return JSONResponse(resultado,status_code=202 if resultado['criada'] else 200)
        if caminho=='/api/painel/inteligencia/curadoria':
            if dados.get('ensaio'):
                return JSONResponse(await fluxo.curar_ensaio(r,str(dados['ensaio']),str(dados['id']),str(dados['situacao'])))
            return JSONResponse(await r.curar(str(dados['id']),str(dados['situacao'])))
        if caminho=='/api/painel/inteligencia/revisar':
            if dados.get('ensaio'):return JSONResponse(await fluxo.revisar_ensaio(r,str(dados['ensaio']),str(dados['id'])))
            return JSONResponse(await r.revisar_preparacao(str(dados['id'])))
        if caminho=='/api/painel/inteligencia/estilo':
            return JSONResponse({'estilo':await r.estilo(str(dados['estilo'])),'aprendizado_factual':False})
        return JSONResponse({'erro':'Operação não permitida. A Entrega2 não envia candidaturas ou mensagens.'},status_code=405)
    except (ValueError,TypeError,KeyError):
        return JSONResponse({'erro':'Dados inválidos, fonte pendente ou registro indisponível. Confira os campos e as evidências.'},status_code=400)
