"""Operações internas do painel e manutenção persistente, sem escrita nas fontes."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, NAMESPACE_URL, uuid4, uuid5


class OperacaoPostgres:
    async def estado_operacional(self):
        async with self.pool.acquire() as c:
            fontes = await c.fetch("""SELECT DISTINCT ON (tipo) tipo,situacao,ultima_sincronizacao
                FROM fontes ORDER BY tipo,ultima_sincronizacao DESC NULLS LAST""")
            incidentes = await c.fetch("SELECT causa,severidade,detalhe_sanitizado,criado_em FROM incidentes WHERE situacao='aberto' ORDER BY criado_em DESC")
            backup = await c.fetchval("SELECT max(criado_em) FROM eventos_auditoria WHERE evento='backup_concluido'")
        agora = datetime.now(timezone.utc)
        itens = [{**dict(f), 'ultima_sincronizacao': f['ultima_sincronizacao'].isoformat() if f['ultima_sincronizacao'] else None,
                  'desatualizada': not f['ultima_sincronizacao'] or agora-f['ultima_sincronizacao'] > timedelta(hours=24)} for f in fontes]
        return {'fontes': itens, 'incidentes': [{**dict(i),'criado_em':i['criado_em'].isoformat()} for i in incidentes],
                'ultimo_backup': backup.isoformat() if backup else None,
                'situacao': 'degradada' if incidentes or len(itens)<2 or any(f['desatualizada'] or f['situacao']!='ativa' for f in itens) else 'operacional'}

    async def registrar_fonte_falha(self, tipo, identificador, classe):
        from luna_carreiras.adaptadores.postgres import _fonte_id
        async with self.pool.acquire() as c, c.transaction():
            await c.execute("""INSERT INTO fontes(id,tipo,identificador,situacao) VALUES($1,$2,$3,'falha')
                ON CONFLICT(tipo,identificador) DO UPDATE SET situacao='falha'""", _fonte_id(f'{tipo}:{identificador}'),tipo,identificador)
            await c.execute("""INSERT INTO incidentes(id,causa,severidade,situacao,detalhe_sanitizado,criado_em)
                VALUES($1,$2,'alerta','aberto',$3,now()) ON CONFLICT(id) DO UPDATE
                SET situacao='aberto',resolvido_em=NULL,detalhe_sanitizado=EXCLUDED.detalhe_sanitizado""",
                uuid5(NAMESPACE_URL,'luna-fonte:'+tipo),tipo,'Leitura indisponível: '+classe)

    async def registrar_fonte_recuperada(self, tipo):
        async with self.pool.acquire() as c, c.transaction():
            r=await c.execute("UPDATE incidentes SET situacao='resolvido',resolvido_em=now() WHERE causa=$1 AND situacao='aberto'",tipo)
            if r!='UPDATE 0': await self._auditar_conexao(c,'fonte_recuperada','executor','confirmada',tipo)

    async def processar_lembretes(self):
        async with self.pool.acquire() as c, c.transaction():
            linhas=await c.fetch("""UPDATE lembretes l SET situacao='disponivel' FROM compromissos a
                WHERE l.compromisso_id=a.id AND a.situacao<>'cancelado' AND l.situacao='pendente'
                AND l.instante<=now() AND a.fim>=now() RETURNING l.id""")
            for l in linhas: await self._auditar_conexao(c,'lembrete_disponivel','executor','painel',str(l['id']))
        return len(linhas)

    async def listar_lembretes(self):
        from luna_carreiras.acompanhamento.leituras import agenda
        realizados={a['id'] for a in await agenda(self) if a['situacao']=='realizado'}
        itens=await self._listar("""SELECT l.id::text,a.titulo,l.antecedencia_minutos,l.instante,a.id::text AS compromisso_id
            FROM lembretes l JOIN compromissos a ON a.id=l.compromisso_id
            WHERE l.situacao='disponivel' AND a.situacao<>'cancelado' AND a.fim>=now() ORDER BY l.instante""")
        return [item for item in itens if item['compromisso_id'] not in realizados]

    async def alterar_agenda(self, identificador, dados):
        async with self.pool.acquire() as c, c.transaction():
            await c.execute("SELECT pg_advisory_xact_lock(7602101)")
            atual=await c.fetchrow('SELECT * FROM compromissos WHERE id=$1 FOR UPDATE',UUID(identificador))
            if not atual: raise ValueError('Compromisso não encontrado.')
            if dados.get('acao')=='cancelar':
                await c.execute("UPDATE compromissos SET situacao='cancelado' WHERE id=$1",atual['id'])
                await c.execute("UPDATE lembretes SET situacao='cancelado' WHERE compromisso_id=$1",atual['id'])
            else:
                inicio=datetime.fromisoformat(dados['inicio'].replace('Z','+00:00'))
                fim=datetime.fromisoformat(dados['fim'].replace('Z','+00:00'))
                if inicio.tzinfo is None or fim.tzinfo is None: raise ValueError('Informe o fuso horário.')
                if fim<=inicio: raise ValueError('O fim deve ser posterior ao início.')
                if await c.fetchval("SELECT 1 FROM compromissos WHERE id<>$3 AND situacao<>'cancelado' AND inicio<$2 AND fim>$1",inicio,fim,atual['id']):
                    raise ValueError('Existe compromisso no mesmo intervalo.')
                titulo=str(dados.get('titulo',atual['titulo'])).strip()
                if not titulo or len(titulo)>200: raise ValueError('Informe um título de até 200 caracteres.')
                await c.execute('UPDATE compromissos SET titulo=$2,inicio=$3,fim=$4 WHERE id=$1',atual['id'],titulo,inicio,fim)
                await c.execute("UPDATE lembretes SET instante=$2::timestamptz-antecedencia_minutos*interval '1 minute',situacao='pendente' WHERE compromisso_id=$1",atual['id'],inicio)
            await self._auditar_conexao(c,'agenda_alterada','painel','concluida',str(atual['id']))
        return {'id':identificador,'situacao':'atualizado'}

    async def revisar_pendencia(self, identificador, acao, candidatura=None):
        if acao not in {'relevante','descartar','associar','desfazer'}: raise ValueError('Ação de revisão inválida.')
        async with self.pool.acquire() as c, c.transaction():
            p=await c.fetchrow('SELECT * FROM pendencias WHERE id=$1 FOR UPDATE',UUID(identificador))
            if not p: raise ValueError('Pendência não encontrada.')
            if acao=='desfazer':
                d=await c.fetchrow("SELECT * FROM decisoes_consolidacao WHERE fundamento=$1 AND reversivel=true ORDER BY criado_em DESC LIMIT 1 FOR UPDATE",'pendencia:'+identificador)
                if not d: raise ValueError('Não há revisão reversível.')
                anterior=json.loads(d['decisao'])
                for m in anterior['mensagens']:
                    await c.execute('UPDATE mensagens SET situacao=$2 WHERE id=$1',UUID(m['id']),m['situacao'])
                await c.execute("UPDATE vinculos_registros SET confianca='revogada' WHERE id=$1",d['id'])
                await c.execute('UPDATE decisoes_consolidacao SET reversivel=false WHERE id=$1',d['id'])
                await c.execute("UPDATE pendencias SET situacao='aberta',resolvido_em=NULL WHERE id=$1",p['id'])
            else:
                if p['situacao']!='aberta': raise ValueError('Pendência já revisada; use desfazer antes de alterar.')
                ms=await c.fetch("""SELECT m.id,m.situacao,m.registro_origem_id FROM mensagens m JOIN registros_origem r ON r.id=m.registro_origem_id
                    WHERE ('zoho-mail|'||r.identificador_externo)=$1 FOR UPDATE OF m""",p['origem'])
                if not ms: raise ValueError('Esta pendência não é uma mensagem revisável.')
                decisao=uuid4()
                if acao=='associar':
                    if not candidatura or not await c.fetchval('SELECT 1 FROM candidaturas WHERE id=$1',UUID(candidatura)): raise ValueError('Selecione uma candidatura existente.')
                    await c.execute("INSERT INTO vinculos_registros(id,registro_origem_id,tipo_entidade,entidade_id,confianca,criado_em) VALUES($1,$2,'candidatura',$3,'confirmada_pelo_usuario',now())",decisao,ms[0]['registro_origem_id'],UUID(candidatura))
                antes=json.dumps({'mensagens':[{'id':str(m['id']),'situacao':m['situacao']} for m in ms],'acao':acao})
                await c.execute('INSERT INTO decisoes_consolidacao(id,decisao,fundamento,criado_em) VALUES($1,$2,$3,now())',decisao,antes,'pendencia:'+identificador)
                for m in ms: await c.execute('UPDATE mensagens SET situacao=$2 WHERE id=$1',m['id'],'descartada' if acao=='descartar' else 'relevante')
                await c.execute("UPDATE pendencias SET situacao='resolvida',resolvido_em=now() WHERE id=$1",p['id'])
            await self._auditar_conexao(c,'revisao_'+acao,'painel','concluida','pendencia='+identificador)
        return {'id':identificador,'situacao':'aberta' if acao=='desfazer' else 'resolvida'}

    async def listar_revisoes(self):
        return await self._listar("""SELECT p.id::text,p.tipo,p.descricao,p.resolvido_em FROM pendencias p
            WHERE p.situacao='resolvida' AND EXISTS(SELECT 1 FROM decisoes_consolidacao d WHERE d.fundamento='pendencia:'||p.id::text AND d.reversivel)
            ORDER BY p.resolvido_em DESC LIMIT 20""")
