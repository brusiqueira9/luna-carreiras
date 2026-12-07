"""Rotina diária sobre a fila persistente existente, sem criar executor novo."""
from datetime import datetime,timezone
from uuid import UUID,uuid4
import json
from .catalogo import CATALOGO,IDS_ATIVOS,selecionar
from .datas import FUSO,recencia,proxima_janela

def codificar(d):return json.dumps(d,ensure_ascii=False,default=str)
def objeto(d):return json.loads(d) if isinstance(d,str) else d

class RepositorioBusca:
    def __init__(self,base):self.base=base;self.pool=base.pool

    async def configurar(self,d):
        if not isinstance(d,dict) or set(d)!={'ativa','hora','fontes','revisao'} or type(d['ativa']) is not bool or type(d['hora']) is not int or not 14<=d['hora']<=22:raise ValueError('Configuração inválida.')
        selecionar(d['fontes'])
        async with self.pool.acquire() as c,c.transaction():
            await c.execute('SELECT pg_advisory_xact_lock(7602201)')
            revisao=await c.fetchval('SELECT atualizado_em FROM configuracao_busca WHERE id=1 FOR UPDATE')
            if not isinstance(d['revisao'],str) or datetime.fromisoformat(d['revisao'])!=revisao:raise ValueError('Configuração mudou; atualize antes de salvar.')
            await c.execute('UPDATE configuracao_busca SET ativa=$1,hora=$2,fontes=$3,atualizado_em=now() WHERE id=1',d['ativa'],d['hora'],d['fontes'])
            await self.base._auditar_conexao(c,'busca_configurada','painel','registrada','Somente fontes verificadas; nenhum envio profissional.')
        return {'salva':True}

    async def agendar(self,origem='manual',agora=None):
        if origem not in ('diaria','manual'):raise ValueError('Origem inválida.')
        agora=agora or datetime.now(timezone.utc);local=agora.astimezone(FUSO)
        prevista=proxima_janela(agora)
        async with self.pool.acquire() as c,c.transaction():
            await c.execute('SELECT pg_advisory_xact_lock(7602201)')
            cfg=dict(await c.fetchrow('SELECT * FROM configuracao_busca WHERE id=1 FOR UPDATE'))
            if origem=='diaria' and (not cfg['ativa'] or not cfg['hora']<=local.hour<23 or cfg['dia_agendado']==local.date()):return None
            atual=await c.fetchrow("""SELECT t.id,t.situacao FROM tarefas t JOIN comandos_inteligencia i ON i.tarefa_id=t.id
                WHERE t.tipo='inteligencia' AND t.situacao IN ('pendente','executando')
                AND i.dados->>'acao'='descobrir' AND NOT (i.dados ? 'url') ORDER BY t.criado_em LIMIT 1""")
            if atual:
                tid=atual['id'];criada=False
            else:
                tid=uuid4();criada=True
                config={'fontes':[f for f in cfg['fontes'] if f in IDS_ATIVOS],'hora':cfg['hora'],'ativa':cfg['ativa']}
                await c.execute("""INSERT INTO tarefas(id,tipo,chave_idempotencia,situacao,criado_em,atualizado_em,lease_ate)
                    VALUES($1,'inteligencia',$2,'pendente',now(),now(),$3)""",tid,'busca-'+str(tid),prevista if prevista>agora else None)
                await c.execute("INSERT INTO comandos_inteligencia(tarefa_id,dados) VALUES($1,$2::jsonb)",tid,codificar({'acao':'descobrir','busca_diaria':True,'configuracao':config}))
                await c.execute('INSERT INTO execucoes_busca(tarefa_id,origem,configuracao,prevista_em) VALUES($1,$2,$3::jsonb,$4)',tid,origem,codificar(config),prevista)
                await self.base._auditar_conexao(c,'busca_agendada','rotina' if origem=='diaria' else 'painel','aceita','tarefa='+str(tid)+';envios=0')
            if cfg['ativa'] and cfg['hora']<=local.hour<23:
                await c.execute('UPDATE configuracao_busca SET dia_agendado=$1 WHERE id=1',local.date())
            return {'id':str(tid),'criada':criada,'situacao':'agendada' if criada else atual['situacao']}

    async def estado(self):
        async with self.pool.acquire() as c,c.transaction(readonly=True,isolation='repeatable_read'):
            cfg=dict(await c.fetchrow('SELECT ativa,hora,fontes,dia_agendado,atualizado_em FROM configuracao_busca WHERE id=1'))
            execucoes=[dict(x) for x in await c.fetch("""SELECT e.*,t.situacao AS situacao_tarefa,t.erro_sanitizado,t.lease_ate FROM execucoes_busca e
                JOIN tarefas t ON t.id=e.tarefa_id ORDER BY criada_em DESC LIMIT 5""")]
            ultima=await c.fetchrow("""SELECT e.*,t.situacao AS situacao_tarefa FROM execucoes_busca e JOIN tarefas t ON t.id=e.tarefa_id
                WHERE e.resultado->>'situacao' IN ('concluida','cobertura_parcial') ORDER BY e.concluida_em DESC LIMIT 1""")
            ultima=dict(ultima) if ultima else None
            fontes=[dict(x) for x in await c.fetch('SELECT * FROM estado_fontes_busca')]
        for x in execucoes:
            x['resultado']=objeto(x['resultado'])
            if x['situacao_tarefa']=='pendente' and x['lease_ate'] and x['lease_ate']>x['prevista_em']:x['prevista_em']=x['lease_ate']
        for x in fontes:x['resultado']=objeto(x['resultado'])
        if ultima:ultima['resultado']=objeto(ultima['resultado'])
        from .criterios import CANAIS_PRIORITARIOS,NOTA_MINIMA
        cfg['fontes']=[f for f in cfg['fontes'] if f in IDS_ATIVOS]
        return {'configuracao':cfg,'execucoes':execucoes,'ultima_concluida':ultima,'fontes':fontes,'catalogo':CATALOGO,
            'criterios':{'pais':'Brasil','dias':7,'nota_minima':NOTA_MINIMA},
            'canais_prioritarios':[{'nome':n,'situacao':'Conexão pendente'} for n in CANAIS_PRIORITARIOS],
            'janela':'14h–23h · America/Sao_Paulo','canais_portais':'Não integrados; login pessoal não habilita API empresarial.'}

    async def anterior(self,fonte):
        async with self.pool.acquire() as c:return await c.fetchrow('SELECT * FROM estado_fontes_busca WHERE fonte_id=$1',fonte)

    async def registrar_fonte(self,fonte,resultado,valida):
        async with self.pool.acquire() as c:
            await c.execute("""INSERT INTO estado_fontes_busca(fonte_id,tentativa_em,ultima_valida_em,resultado,ultimo_resultado_valido)
                VALUES($1,now(),CASE WHEN $3 THEN now() ELSE NULL END,$2::jsonb,CASE WHEN $3 THEN $2::jsonb ELSE NULL END)
                ON CONFLICT(fonte_id) DO UPDATE SET tentativa_em=now(),resultado=$2::jsonb,
                ultima_valida_em=CASE WHEN $3 THEN now() ELSE estado_fontes_busca.ultima_valida_em END,
                ultimo_resultado_valido=CASE WHEN $3 THEN $2::jsonb ELSE estado_fontes_busca.ultimo_resultado_valido END""",fonte,codificar(resultado),valida)

    async def terminar(self,tid,resultado):
        async with self.pool.acquire() as c:await c.execute("UPDATE execucoes_busca SET situacao=$2,resultado=$3::jsonb,concluida_em=now() WHERE tarefa_id=$1",UUID(str(tid)),resultado['situacao'],codificar(resultado))

async def enriquecer_lista(base,itens):
    for item in itens:
        m=objeto(item.get('metadados')) or {};item['metadados']=m
        data=recencia({**item,'metadados':m})
        item['publicacao']={k:v for k,v in data.items() if k!='instante'}
        item['selecao_sete_dias']=data['em_7_dias'] and item['estado']=='acessivel'
        from .criterios import selecionar_vaga
        item['selecao_nacional']=selecionar_vaga(item)
    return itens
