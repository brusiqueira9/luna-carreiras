"""Um emissor por vez; nenhum retry após a fronteira de incerteza externa."""
import asyncio,logging,time
from uuid import UUID
from datetime import datetime,timezone
from luna_carreiras.adaptadores.postgres import RepositorioPostgres
from luna_carreiras.comunicacao.repositorio import Comunicacao
from luna_carreiras.comunicacao.regras import recibo_publico
from luna_carreiras.comunicacao.zoho import ZohoSupervisionado,RejeicaoExplicita
from luna_carreiras.comunicacao.diagnostico import registrar,exigir_capacidade

async def executar_proposta(r,b,p,provedor):
    marcou=False;fase='aprovacao_validacao'
    try:
        if not p.get('aprovada_em') or p.get('situacao')!='aprovada':raise ValueError('Sem autorização contextual reservada.')
        if p['modo']=='ensaio':
            cenario=p['conteudo']['cenario']
            if cenario in {'captcha','mfa'}:
                await r.finalizar(b,p,'interacao_humana',{'natureza':'simulacao','motivo':cenario,'envios_externos':0});return
            marcou=True;await r.marcar_requisicao(b,p['id'])
            if cenario in {'timeout','interrupcao'}:
                await r.finalizar(b,p,'resultado_incerto',{'natureza':'simulacao','envios_externos':0,'retry_automatico':False});return
            await r.finalizar(b,p,'simulada',recibo_publico('ensaio-'+p['id'],True));return
        # Expiração é também verificada no início, após espera na fila.
        if datetime.fromisoformat(p['expira_em'])<=datetime.now(timezone.utc):
            await r.finalizar(b,p,'autorizacao_expirada');return
        fase='capacidade_validacao';cap=await asyncio.to_thread(provedor.capacidade);await r.registrar_capacidade(cap)
        exigir_capacidade(cap)
        fase='material_validacao'
        material=await r.conferir_real(p)
        fase='duplicacao_validacao'
        async with b.transaction():
            await b.execute('SELECT pg_advisory_xact_lock(hashtext($1))','luna-proposta-'+p['oportunidade_id'])
            if await r.duplicada(b,p['oportunidade_id'],p['id']):raise ValueError('Candidatura anterior.')
        # Upload também é escrita externa e só ocorre após aprovação exata da mensagem.
        fase='anexo_upload';anexo=await asyncio.to_thread(provedor.carregar_anexo,material['pdf'])
        if datetime.fromisoformat(p['expira_em'])<=datetime.now(timezone.utc):
            await r.finalizar(b,p,'autorizacao_expirada');return
        marcou=True;fase='marco_persistencia';await r.marcar_requisicao(b,p['id'])
        fase='mensagem_preparacao'
        identificador=await asyncio.to_thread(provedor.enviar,p['conteudo'],anexo)
        fase='resultado_persistencia'
        await r.finalizar(b,p,'aceita_provedor',recibo_publico(identificador))
    except RejeicaoExplicita as erro:
        await r.finalizar(b,p,'falha_rejeitada' if marcou else 'falha_antes_envio',diagnostico=registrar(erro,fase))
    except Exception as erro:
        # Inclui resposta malformada, falha ao gravar comprovante e perda de conexão.
        # Se o banco também estiver indisponível, a recuperação usa requisicao_em.
        await r.finalizar(b,p,'resultado_incerto' if marcou else 'falha_antes_envio',diagnostico=registrar(erro,fase))

async def ciclo(r,provedor):
    from luna_carreiras.comunicacao.homologacao import HomologacaoZoho
    homologacao=HomologacaoZoho(r.base)
    async with r.pool.acquire() as b:
        if not await b.fetchval('SELECT pg_try_advisory_lock(19019,3)'):return
        try:
            await r.recuperar(b)
            await homologacao.recuperar(b)
            p=await r.reservar(b)
            if p:await executar_proposta(r,b,p,provedor)
            else:
                teste=await homologacao.reservar(b)
                if teste:await homologacao.executar(b,teste,provedor)
            await r.acompanhar(b)
        finally:await b.execute('SELECT pg_advisory_unlock(19019,3)')

async def principal():
    base=await RepositorioPostgres.criar_de_ambiente();r=Comunicacao(base);provedor=ZohoSupervisionado();ultima=0
    try:
        while True:
            try:
                if time.monotonic()-ultima>300:
                    await r.registrar_capacidade(await asyncio.to_thread(provedor.capacidade));ultima=time.monotonic()
                await ciclo(r,provedor)
            except Exception as erro:registrar(erro,'ciclo_comunicacao')
            await asyncio.sleep(5)
    finally:await base.fechar()

if __name__=='__main__':asyncio.run(principal())
