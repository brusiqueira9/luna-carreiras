"""Projeções coerentes para o painel, preservando o histórico importado."""
from .regras import projetar_compromissos
from .repositorio import eventos_conexao,aplicar_listas,converter

async def listar(base):
    async with base.pool.acquire() as c,c.transaction(isolation='repeatable_read',readonly=True):
        cs=await c.fetch('''SELECT c.id::text,c.situacao,c.evidencias,v.titulo AS vaga,e.nome AS empresa,
            p.situacao AS processo,c.criado_em,c.atualizado_em FROM candidaturas c
            LEFT JOIN vagas v ON v.id=c.vaga_id LEFT JOIN empresas e ON e.id=v.empresa_id
            LEFT JOIN processos_seletivos p ON p.candidatura_id=c.id ORDER BY c.atualizado_em DESC''')
        ps=await c.fetch('SELECT id::text,candidatura_id::text,situacao,etapa,criado_em,atualizado_em FROM processos_seletivos')
        evs=await eventos_conexao(c)
    candidaturas,processos=aplicar_listas(cs,ps,evs)
    candidaturas.sort(key=lambda c:c['atualizado_em'],reverse=True)
    return {'candidaturas':[converter(x) for x in candidaturas],'processos':[converter(x) for x in processos]}

async def agenda(base):
    async with base.pool.acquire() as c,c.transaction(isolation='repeatable_read',readonly=True):
        rows=await c.fetch('''SELECT a.*,v.titulo AS vaga,e.nome AS empresa,
            COALESCE((SELECT max(sequencia) FROM eventos_acompanhamento WHERE candidatura_id=a.candidatura_id),0) AS revisao
            FROM compromissos a LEFT JOIN candidaturas ca ON ca.id=a.candidatura_id
            LEFT JOIN vagas v ON v.id=ca.vaga_id LEFT JOIN empresas e ON e.id=v.empresa_id ORDER BY a.inicio''')
        eventos=await eventos_conexao(c)
    return [converter(x) for x in projetar_compromissos(rows,eventos)]
