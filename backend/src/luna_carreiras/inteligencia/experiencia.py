"""Contexto do fluxo, reutilização de material e ensaios sem intenção profissional."""
from uuid import UUID,uuid4
from hashlib import sha256
from luna_carreiras.inteligencia.repositorio import publico,codificar


async def ensaio(r,identificador):
    async with r.pool.acquire() as b:
        linha=await b.fetchrow("SELECT * FROM ensaios_experiencia WHERE id=$1 AND criado_em>now()-interval '24 hours'",UUID(identificador))
    if not linha:raise ValueError('Sessão de teste indisponível; nenhuma decisão real foi aplicada.')
    return publico(linha)


async def criar_ensaio(r,oid):
    await r.oportunidade(oid)
    async with r.pool.acquire() as b,b.transaction():
        linha=await b.fetchrow('INSERT INTO ensaios_experiencia(id,oportunidade_id) VALUES($1,$2) RETURNING *',uuid4(),UUID(oid))
        await r.base._auditar_conexao(b,'ensaio_experiencia_criado','homologacao','simulacao','Nenhuma intenção profissional registrada.')
    return publico(linha)


async def curar_ensaio(r,identificador,oid,situacao):
    if situacao not in {'nova','priorizada','revisar','arquivada'}:raise ValueError('Decisão inválida.')
    sessao=await ensaio(r,identificador)
    if sessao['oportunidade_id']!=oid:raise ValueError('Oportunidade não pertence ao ensaio.')
    async with r.pool.acquire() as b,b.transaction():
        linha=await b.fetchrow('UPDATE ensaios_experiencia SET curadoria=$2,atualizado_em=now() WHERE id=$1 RETURNING *',UUID(identificador),situacao)
        await r.base._auditar_conexao(b,'decisao_simulada','homologacao','sem_intencao_profissional',f'ensaio={identificador};situacao={situacao}')
    return {**publico(linha),'simulada':True}


async def revisar_ensaio(r,identificador,pid):
    sessao=await ensaio(r,identificador);p=await r.preparacao(pid)
    if p['oportunidade_id']!=sessao['oportunidade_id']:raise ValueError('Material fora do ensaio.')
    async with r.pool.acquire() as b,b.transaction():
        await b.execute('UPDATE ensaios_experiencia SET material_revisado=true,atualizado_em=now() WHERE id=$1',UUID(identificador))
        await r.base._auditar_conexao(b,'revisao_simulada','homologacao','sem_alterar_material',f'ensaio={identificador};preparacao={pid}')
    return {'simulada':True,'situacao':'revisada_no_ensaio'}


async def reutilizar_preparacao(r,oid,tipo):
    async with r.pool.acquire() as b:
        pid=await b.fetchval('SELECT id FROM preparacoes WHERE oportunidade_id=$1 AND tipo=$2 ORDER BY versao DESC LIMIT 1',UUID(oid),tipo)
    if pid:return {'preparacao_id':str(pid),'situacao':'disponivel','reutilizada':True}
    return None


def chave_preparacao(oid,tipo,ajustes=None):
    return 'experiencia-'+sha256(codificar({'oportunidade':oid,'tipo':tipo,'ajustes':ajustes}).encode()).hexdigest()
