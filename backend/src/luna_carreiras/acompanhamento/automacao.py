"""Consome mensagens já importadas; não consulta nem modifica a caixa postal."""
import asyncio
from datetime import datetime, timezone
from uuid import UUID,uuid5,NAMESPACE_URL
from zoneinfo import ZoneInfo
from .repositorio import RepositorioAcompanhamento,eventos_conexao,origens_mensagem
from .regras import objeto,ativos,negativa_explicita,correspondencias,DESFECHOS

async def processar(base):
    r=RepositorioAcompanhamento(base)
    contagem={'aplicadas':0,'pendentes':0,'sem_acao':0}
    async with r.pool.acquire() as c,c.transaction():
        if not await c.fetchval('SELECT pg_try_advisory_xact_lock(7602112)'):
            return contagem
        refs=[dict(x) for x in await c.fetch('SELECT * FROM referencias_acompanhamento')]
        aplicadas=await c.fetch("""SELECT a.*,m.registro_origem_id,m.remetente,m.assunto,m.conteudo
            FROM mensagens_acompanhamento a JOIN mensagens m ON m.id=a.mensagem_id WHERE a.situacao='aplicada'""")
        for anterior in aplicadas:
            origens=await origens_mensagem(c,anterior['mensagem_id'])
            vinculos={str(x['entidade_id']) for x in await c.fetch("""SELECT entidade_id FROM vinculos_registros
                WHERE registro_origem_id=ANY($1::uuid[]) AND confianca='confirmada_pelo_usuario' AND tipo_entidade='candidatura'""",origens)}
            if vinculos|correspondencias(dict(anterior),refs)!={str(anterior['candidatura_id'])}:
                cid=str(anterior['candidatura_id'])
                await r._candidatura(c,cid)
                for e in ativos(await eventos_conexao(c,cid)):
                    if e['mensagem_id']==anterior['mensagem_id']:
                        await r._inserir(c,cid,'correcao',{'descricao':'Vínculo de mensagem revogado ou divergente'},
                            'vinculo-revogado:'+str(e['id']),origem='email',alvo=e['id'])
                await c.execute("""UPDATE mensagens_acompanhamento SET situacao='pendente',motivo='Vínculo revogado; conferir associação',atualizado_em=now()
                    WHERE mensagem_id IN (SELECT id FROM mensagens WHERE registro_origem_id=ANY($1::uuid[]))""",origens)
        mensagens=await c.fetch("""SELECT m.*,ro.identificador_externo,ro.fonte_id FROM mensagens m
            JOIN registros_origem ro ON ro.id=m.registro_origem_id
            LEFT JOIN mensagens_acompanhamento a ON a.mensagem_id=m.id
            WHERE m.conteudo IS NOT NULL AND (a.mensagem_id IS NULL OR a.situacao='pendente')
            ORDER BY m.criado_em DESC LIMIT 500""")
        for linha in mensagens:
            m=dict(linha)
            previa=await c.fetchrow("""SELECT a.* FROM mensagens_acompanhamento a JOIN mensagens m ON m.id=a.mensagem_id
                JOIN registros_origem ro ON ro.id=m.registro_origem_id
                WHERE ro.fonte_id=$1 AND ro.identificador_externo=$2 AND a.mensagem_id<>$3 AND a.situacao IN ('aplicada','revertida')
                ORDER BY a.atualizado_em DESC LIMIT 1""",m['fonte_id'],m['identificador_externo'],m['id'])
            if previa:
                await c.execute("""INSERT INTO mensagens_acompanhamento(mensagem_id,situacao,motivo,candidatura_id)
                    VALUES($1,$2,'Versão da mesma mensagem já tratada',$3) ON CONFLICT(mensagem_id) DO UPDATE SET
                    situacao=EXCLUDED.situacao,motivo=EXCLUDED.motivo,candidatura_id=EXCLUDED.candidatura_id,atualizado_em=now()""",m['id'],previa['situacao'],previa['candidatura_id'])
                continue
            if not negativa_explicita(m['assunto'],m['conteudo']):
                situacao,motivo,cid='sem_acao','Sem declaração inequívoca de negativa no trecho disponível',None
            else:
                vinculadas={str(x['entidade_id']) for x in await c.fetch("""SELECT entidade_id FROM vinculos_registros
                    WHERE registro_origem_id=ANY($1::uuid[]) AND tipo_entidade='candidatura' AND confianca='confirmada_pelo_usuario'""",await origens_mensagem(c,m['id']))}
                candidatos=vinculadas|correspondencias(m,refs)
                cid=next(iter(candidatos)) if len(candidatos)==1 else None
                situacao,motivo='pendente','Confirme a candidatura; nome de empresa não comprova vínculo'
                if len(candidatos)>1:motivo='Mais de uma candidatura corresponde aos identificadores'
                if cid:
                    cand=await r._candidatura(c,cid)
                    eventos=await eventos_conexao(c,cid)
                    data_email=m['criado_em'].astimezone(ZoneInfo('America/Sao_Paulo')).date()
                    from luna_carreiras.estrategia.calculos import dia
                    envio=dia(objeto(cand['evidencias']).get('data'))
                    envios=[e['data_fato'] for e in ativos(eventos) if e['tipo']=='envio_confirmado' and e['data_fato']]
                    if envios:envio=max(envios)
                    posteriores=[e for e in ativos(eventos) if e['tipo'] in DESFECHOS and (e['data_fato'] or e['criado_em'].date())>=data_email]
                    if envio and data_email<envio:motivo='Mensagem anterior ao envio; revisão necessária'
                    elif posteriores:motivo='Há atualização da mesma data ou posterior; confira a sequência'
                    else:
                        await r._inserir(c,cid,'negativa',{'descricao':'Negativa explícita em e-mail associado','assunto':m['assunto'],
                            'fundamento':'Associação confirmada pelo titular' if vinculadas else 'Remetente e protocolo exatos registrados pelo titular'},
                            'negativa-email:'+str(m['id'])+':'+str(max((e['sequencia'] for e in eventos),default=0)),data_email,'email',m['id'])
                        situacao,motivo='aplicada','Negativa explícita com associação comprovada'
            await c.execute("""INSERT INTO mensagens_acompanhamento(mensagem_id,situacao,motivo,candidatura_id)
                VALUES($1,$2,$3,$4) ON CONFLICT(mensagem_id) DO UPDATE SET
                situacao=$2,motivo=$3,candidatura_id=$4,atualizado_em=now()""",m['id'],situacao,motivo,UUID(cid) if cid else None)
            origem='zoho-mail|'+m['identificador_externo']
            if situacao=='pendente':
                await c.execute("""INSERT INTO pendencias(id,tipo,descricao,situacao,origem,criado_em)
                    VALUES($1,'associacao_mensagem','Negativa recebida: conferir candidatura','aberta',$2,now())
                    ON CONFLICT(id) DO NOTHING""",uuid5(NAMESPACE_URL,'negativa-pendente:'+str(m['fonte_id'])+':'+m['identificador_externo']),origem)
            elif situacao=='aplicada':
                await c.execute("UPDATE pendencias SET situacao='resolvida',resolvido_em=now() WHERE origem=$1 AND tipo='associacao_mensagem' AND situacao='aberta'",origem)
            contagem[{'aplicada':'aplicadas','pendente':'pendentes','sem_acao':'sem_acao'}[situacao]]+=1
    return contagem

async def acompanhar(base,estado):
    while True:
        try:
            resultado=await processar(base)
            estado.update(situacao='ativo',verificado_em=datetime.now(timezone.utc).isoformat(),resultado=resultado)
        except Exception as erro:
            estado.update(situacao='indisponivel',classe=type(erro).__name__,verificado_em=datetime.now(timezone.utc).isoformat())
        await asyncio.sleep(30)
