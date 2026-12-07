"""Fila persistente própria; não disputa tarefas Drive/Zoho nem envia dados externos."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timezone, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from luna_carreiras.adaptadores.postgres import RepositorioPostgres
from luna_carreiras.inteligencia.coleta import LeitorPublico, descobrir, validar_url, AcessoFonteRecusado
from luna_carreiras.inteligencia.fontes import FONTES
from luna_carreiras.inteligencia.ia import selecionar_evidencias
from luna_carreiras.inteligencia.preparacao import preparar_curriculo, preparar_entrevista, preparar_formulario
from luna_carreiras.inteligencia.repositorio import RepositorioInteligencia, decodificar, codificar
from luna_carreiras.tarefas.executor import _manter_lease


async def processar(r: RepositorioInteligencia, tarefa: dict, dados: dict) -> dict:
    perfil=await r.perfil()
    if dados['acao']=='descobrir':
        if dados.get('busca_diaria'):
            from luna_carreiras.busca.executor import executar
            return await executar(r,tarefa,dados)
        if dados.get('url'):
            url=validar_url(str(dados['url']))
            origem=next((f for f in FONTES if url.startswith(f['url'].split('/jobs/')[0].rstrip('/')+'/')),None)
            fontes=[{**(origem or {'nome':'Endereço informado para revisão','oficial':False}), 'url':url}]
        else:fontes=FONTES
        resultados=[];novas=0;ids=[]
        for fonte in fontes:
            try:
                vagas,estado=await asyncio.to_thread(descobrir,fonte,LeitorPublico())
                for vaga in vagas:
                    from luna_carreiras.busca.criterios import selecionar_vaga
                    from luna_carreiras.inteligencia.pontuacao import avaliar
                    if not selecionar_vaga({**vaga,'detalhes':avaliar(vaga,perfil)})['elegivel']:
                        continue
                    oid,nova=await r.salvar_oportunidade(vaga,perfil);novas+=int(nova);ids.append(oid)
                resultados.append({**estado,'vagas':len(vagas)})
            except Exception as erro:
                resultados.append({'fonte':fonte['nome'],'situacao':'limitacao_da_fonte','erro':type(erro).__name__,
                    'orientacao':'Acesso não confirmado; preservar última evidência, sem contorno de restrições.'})
        if not ids and all(x['situacao']=='limitacao_da_fonte' for x in resultados):
            raise ValueError('Nenhuma fonte pôde ser consultada; revisão das fontes necessária.')
        return {'oportunidades':len(set(ids)),'novas':novas,'fontes':resultados,'envios_externos':0}
    if dados['acao']=='preparar':
        vaga=await r.oportunidade(dados['oportunidade_id'])
        if vaga['estado']!='acessivel' or vaga.get('valida_ate') and vaga['valida_ate']<datetime.now(timezone.utc):
            raise ValueError('Anúncio encerrado ou indisponível; não preparar como oportunidade atual.')
        if (datetime.now(timezone.utc)-vaga['verificada_em']).total_seconds()>172800:
            raise ValueError('Revalide a oportunidade antes de preparar material.')
        tipo=dados['tipo'];estilo=await r.estilo()
        async with r.pool.acquire() as banco:
            modelo=await banco.fetchval('SELECT modelo FROM avaliacoes_ia_local WHERE selecionado ORDER BY criado_em DESC LIMIT 1')
        apoio=await asyncio.to_thread(selecionar_evidencias,vaga,perfil,modelo or '') if not dados.get('ajustes') else {'situacao':'edicao_humana','uso':'Ajustes limitados às fontes comprovadas.'}
        if apoio.get('situacao')=='validada':vaga['_evidencias_prioritarias']=apoio['ids']
        html=pdf=None
        if tipo=='curriculo':conteudo,html,pdf=await asyncio.to_thread(preparar_curriculo,vaga,perfil,dados.get('ajustes'))
        elif tipo=='entrevista':conteudo=preparar_entrevista(vaga,perfil,estilo)
        elif tipo=='formulario':conteudo=preparar_formulario(vaga,perfil,dados.get('perguntas',[]))
        else:raise ValueError('Tipo de preparação não autorizado.')
        conteudo['apoio_ia']=apoio
        pid=await r.salvar_preparacao(str(vaga['id']),tarefa['id'],tipo,conteudo,perfil.fontes(),html,pdf)
        return {'preparacao_id':pid,'tipo':tipo,'situacao':'revisao_humana','envios_externos':0}
    raise ValueError('Ação fora da Entrega2.')


async def ciclo(base):
    r=RepositorioInteligencia(base)
    tarefa=await base.reivindicar_tarefa(tipo='inteligencia')
    if not tarefa:return
    local=datetime.now(ZoneInfo('America/Sao_Paulo'))
    if (tarefa['chave_idempotencia'].startswith(('e2-descobrir-','busca-'))) and not 14<=local.hour<23:
        proxima=local.replace(hour=14,minute=0,second=0,microsecond=0)
        if local.hour>=23:proxima+=timedelta(days=1)
        async with base.pool.acquire() as b:
            await b.execute("UPDATE tarefas SET situacao='pendente',lease_ate=$3,tentativas=greatest(tentativas-1,0) WHERE id=$1 AND tentativas=$2",UUID(tarefa['id']),tarefa['tentativas'],proxima)
        return
    renovacao=asyncio.create_task(_manter_lease(base,tarefa));trabalho=None
    try:
        comando=await r.comando(tarefa['id'])
        trabalho=asyncio.create_task(processar(r,tarefa,comando['dados']))
        prontas,_=await asyncio.wait((renovacao,trabalho),return_when=asyncio.FIRST_COMPLETED)
        if renovacao in prontas:await renovacao
        resultado=await trabalho
        if not await base.renovar_tarefa(tarefa['id'],tarefa['tentativas']):raise RuntimeError('Lease perdido.')
        await r.resultado(tarefa['id'],resultado)
        await base.concluir_tarefa(tarefa['id'],tarefa['tentativas'])
    except Exception as erro:
        await r.resultado(tarefa['id'],{'erro':'Preparação/coleta não concluída. Confira fontes, validade, limites e revisão humana.',
            'tipo':type(erro).__name__,'envios_externos':0})
        if tarefa['tentativas']>=3:
            async with base.pool.acquire() as b,b.transaction():
                await b.execute("UPDATE tarefas SET situacao='falha',lease_ate=NULL,erro_sanitizado=$3,atualizado_em=now() WHERE id=$1 AND tentativas=$2",UUID(tarefa['id']),tarefa['tentativas'],type(erro).__name__)
                await base._auditar_conexao(b,'inteligencia_requer_revisao','executor_inteligencia','limite_tentativas',f"tarefa={tarefa['id']};envios=0")
        else:await base.falhar_tarefa(tarefa['id'],type(erro).__name__,tarefa['tentativas'])
    finally:
        for processo in (renovacao,trabalho):
            if processo:
                processo.cancel()
                with suppress(asyncio.CancelledError,Exception):await processo


async def principal():
    base=await RepositorioPostgres.criar_de_ambiente();r=RepositorioInteligencia(base)
    try:
        while True:
            try:
                local=datetime.now(ZoneInfo('America/Sao_Paulo'))
                from luna_carreiras.busca.repositorio import RepositorioBusca
                await RepositorioBusca(base).agendar('diaria')
                await ciclo(base)
            except Exception as erro:
                print('inteligencia_indisponivel:'+type(erro).__name__,flush=True)
            await asyncio.sleep(5)
    finally:await base.fechar()


if __name__=='__main__':asyncio.run(principal())
