"""Ensaio de envio real estritamente para a própria conta, com aprovação individual."""
import asyncio
from datetime import datetime,timezone
from hashlib import sha256
from html import escape
from uuid import UUID,uuid4

from luna_carreiras.comunicacao.regras import assinatura,email_valido,recibo_publico
from luna_carreiras.comunicacao.zoho import RejeicaoExplicita
from luna_carreiras.comunicacao.diagnostico import na_fase,registrar,exigir_capacidade
from luna_carreiras.inteligencia.repositorio import publico,codificar,decodificar

NOME_ANEXO='Luna Carreiras - Teste Zoho.pdf'
ASSUNTO='Luna Carreiras — teste supervisionado de envio Zoho'
CORPO=('Olá,\n\nEsta é uma mensagem de teste da integração Zoho da Luna Carreiras.\n\n'
       'O objetivo é conferir o envio supervisionado, a preservação dos acentos e o anexo PDF de homologação. '
       'Esta mensagem não é uma candidatura e não foi enviada a recrutadores.\n\n'
       'Anexo: Luna Carreiras - Teste Zoho.pdf, contendo apenas a identificação e a finalidade deste teste.\n\n'
       'Atenciosamente,\n')

def validar_teste(conteudo,capacidade,anexo):
    alvo=capacidade.get('remetente')
    if not capacidade.get('envio_permitido') or not email_valido(alvo):raise ValueError('Integração de envio ainda não pronta.')
    if conteudo.get('destinatario')!=alvo or conteudo.get('remetente')!=alvo:raise ValueError('Teste restrito à própria conta autenticada.')
    if conteudo.get('assunto')!=ASSUNTO or conteudo.get('corpo')!=CORPO:raise ValueError('Mensagem diferente da revisão técnica.')
    with na_fase('assinatura_validacao'):
        if conteudo.get('assinatura_html')!=capacidade.get('assinatura_html'):raise ValueError('Assinatura mudou.')
    with na_fase('pdf_validacao'):
        if conteudo.get('arquivo')!=NOME_ANEXO or not anexo or not bytes(anexo).startswith(b'%PDF-') or sha256(bytes(anexo)).hexdigest()!=conteudo.get('pdf_sha256'):raise ValueError('PDF diverge da revisão.')

class HomologacaoZoho:
    def __init__(self,base):self.base=base;self.pool=base.pool

    async def ultimo(self):
        async with self.pool.acquire() as b:l=await b.fetchrow('SELECT * FROM testes_envio_zoho ORDER BY criado_em DESC LIMIT 1')
        if not l:return None
        p=publico(l);p.pop('anexo',None);p['recibo']=decodificar(p.get('recibo'));return p

    async def preparar(self,capacidade):
        if not capacidade.get('envio_permitido'):raise ValueError('Conclua o consentimento antes de preparar o envio.')
        async with self.pool.acquire() as b:
            existente=await b.fetchrow("SELECT id FROM testes_envio_zoho WHERE situacao IN ('revisao','aprovado','executando','incerto') ORDER BY criado_em DESC LIMIT 1")
        if existente:return await self.ultimo()
        html='<!doctype html><meta charset="utf-8"><style>@page{size:A4;margin:24mm}body{font:12pt sans-serif}h1{font-size:20pt}</style><h1>Luna Carreiras — teste Zoho</h1><p>Documento técnico de homologação.</p><p>Finalidade: verificar o envio de um PDF para a própria conta Zoho, com aprovação humana.</p><p>Não contém currículo, candidatura, credenciais ou dados profissionais.</p>'
        try:
            with na_fase('pdf_geracao'):
                from weasyprint import HTML
                anexo=await asyncio.to_thread(lambda:HTML(string=html).write_pdf())
        except Exception as erro:
            registrar(erro,'pdf_geracao')
            raise
        c={'remetente':capacidade['remetente'],'destinatario':capacidade['remetente'],
           'assunto':ASSUNTO,'corpo':CORPO,'assinatura_html':capacidade['assinatura_html'],
           'arquivo':NOME_ANEXO,'pdf_sha256':sha256(anexo).hexdigest(),'finalidade':'homologacao_real_para_propria_conta'}
        validar_teste(c,capacidade,anexo)
        async with self.pool.acquire() as b,b.transaction():
            await b.execute('SELECT pg_advisory_xact_lock(19019,5)')
            if await b.fetchval("SELECT EXISTS(SELECT 1 FROM testes_envio_zoho WHERE situacao IN ('revisao','aprovado','executando','incerto'))"):
                raise ValueError('Há uma revisão ou resultado pendente; não criar outro envio.')
            await b.execute('INSERT INTO testes_envio_zoho(id,conteudo,anexo,resumo_sha256) VALUES($1,$2::jsonb,$3,$4) ON CONFLICT(resumo_sha256) DO NOTHING',uuid4(),codificar(c),anexo,assinatura(c))
            await self.base._auditar_conexao(b,'teste_zoho_preparado','homologacao','aguardando_aprovacao','Nenhum upload ou envio autorizado.')
        return await self.ultimo()

    async def aprovar(self,identificador,resumo_sha256,confirmacao):
        if confirmacao!='mensagem_especifica_aprovada_pelo_usuario':raise ValueError('Aprovação humana específica ausente.')
        async with self.pool.acquire() as b,b.transaction():
            p=await b.fetchrow('SELECT * FROM testes_envio_zoho WHERE id=$1 FOR UPDATE',UUID(identificador))
            if not p or p['resumo_sha256']!=resumo_sha256:raise ValueError('Revisão divergente.')
            if p['situacao']!='revisao':return {'id':identificador,'situacao':p['situacao'],'nova_aprovacao':False}
            await b.execute("UPDATE testes_envio_zoho SET situacao='aprovado',aprovado_em=now(),expira_em=now()+interval '15 minutes' WHERE id=$1",UUID(identificador))
            await self.base._auditar_conexao(b,'teste_zoho_aprovado','usuario_contexto_explicito','versao_exata',f'teste={identificador};sha256={resumo_sha256}')
        return {'id':identificador,'situacao':'aprovado','nova_aprovacao':True}

    async def recuperar(self,b):
        await b.execute("UPDATE testes_envio_zoho SET situacao=CASE WHEN requisicao_em IS NULL THEN 'falha_antes_envio' ELSE 'incerto' END,erro='Interrupção: não repetir automaticamente.' WHERE situacao='executando'")
        await b.execute("UPDATE testes_envio_zoho SET situacao='expirado' WHERE situacao='aprovado' AND expira_em<now()")

    async def reservar(self,b):
        async with b.transaction():
            p=await b.fetchrow("SELECT * FROM testes_envio_zoho WHERE situacao='aprovado' AND expira_em>now() ORDER BY aprovado_em LIMIT 1 FOR UPDATE SKIP LOCKED")
            if not p:return None
            await b.execute("UPDATE testes_envio_zoho SET situacao='executando',iniciado_em=now() WHERE id=$1",p['id'])
        return dict(p)

    async def finalizar(self,b,p,situacao,recibo=None,diagnostico=None):
        async with b.transaction():
            if diagnostico is not None:
                await b.execute('UPDATE testes_envio_zoho SET erro=$2 WHERE id=$1',p['id'],codificar(diagnostico))
            await b.execute('UPDATE testes_envio_zoho SET situacao=$2,recibo=$3::jsonb,concluido_em=now() WHERE id=$1',p['id'],situacao,codificar(recibo) if recibo else None)
            await self.base._auditar_conexao(b,'teste_zoho_'+situacao,'executor_comunicacao','sem_retry',f'teste={p["id"]};nao_e_candidatura')

    async def executar(self,b,p,provedor):
        marcou=False;fase='aprovacao_validacao'
        try:
            if p['situacao']!='aprovado' or not p['aprovado_em'] or p['expira_em']<=datetime.now(timezone.utc):raise ValueError('Aprovação ausente ou expirada.')
            c=decodificar(p['conteudo']);fase='capacidade_validacao';cap=await asyncio.to_thread(provedor.capacidade)
            exigir_capacidade(cap)
            fase='material_validacao'
            validar_teste(c,cap,p['anexo'])
            fase='integridade_validacao'
            if assinatura(c)!=p['resumo_sha256']:raise ValueError('Revisão alterada.')
            fase='anexo_upload'
            anexo=await asyncio.to_thread(provedor.carregar_anexo,p['anexo'],c['arquivo'])
            if p['expira_em']<=datetime.now(timezone.utc):
                await self.finalizar(b,p,'expirado');return
            marcou=True;fase='marco_persistencia'
            await b.execute('UPDATE testes_envio_zoho SET requisicao_em=now() WHERE id=$1',p['id'])
            fase='mensagem_preparacao'
            recibo=await asyncio.to_thread(provedor.enviar,c,anexo)
            fase='resultado_persistencia'
            await self.finalizar(b,p,'aceito',recibo_publico(recibo))
        except RejeicaoExplicita as erro:
            await self.finalizar(b,p,'recusado',diagnostico=registrar(erro,fase))
        except Exception as erro:
            await self.finalizar(b,p,'incerto' if marcou else 'falha_antes_envio',diagnostico=registrar(erro,fase))
