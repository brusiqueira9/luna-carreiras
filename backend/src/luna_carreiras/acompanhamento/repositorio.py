"""Comandos internos transacionais; fontes importadas nunca são reescritas."""
from .erros import ErroAcompanhamento
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import re
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL
from .regras import campos_proxima_acao,TIPOS,DESFECHOS,ESTADOS,objeto,texto,data_fato,origem_candidatura,proximo_codigo,ativos,projetar,negativa_explicita,correspondencias,projetar_compromissos,validar_entrevista_realizada

def codificar(d):
    return json.dumps(d,ensure_ascii=False,sort_keys=True,default=str)

def converter(row):
    d=dict(row)
    for k,v in d.items():
        if isinstance(v,UUID):d[k]=str(v)
        elif hasattr(v,'isoformat'):d[k]=v.isoformat()
        elif k in ('dados','detalhes_entrevista'):d[k]=objeto(v)
    return d

async def eventos_conexao(c, candidatura=None):
    if candidatura:
        rows=await c.fetch('SELECT * FROM eventos_acompanhamento WHERE candidatura_id=$1 ORDER BY sequencia',UUID(candidatura))
    else:
        rows=await c.fetch('SELECT * FROM eventos_acompanhamento ORDER BY sequencia')
    return [dict(e) for e in rows]

async def origens_mensagem(c,mid):
    # Uma reimportação pode criar outra versão da origem para o mesmo e-mail.
    return [x['id'] for x in await c.fetch('''SELECT r.id FROM mensagens m
        JOIN registros_origem inicial ON inicial.id=m.registro_origem_id
        JOIN registros_origem r ON r.fonte_id=inicial.fonte_id AND r.identificador_externo=inicial.identificador_externo
        WHERE m.id=$1''',UUID(str(mid))) ]

def aplicar_listas(candidaturas, processos, eventos):
    por={}
    for e in eventos:por.setdefault(str(e['candidatura_id']),[]).append(e)
    cs=[]
    ps=[dict(p) for p in processos]
    for c in candidaturas:
        d=dict(c);cid=str(d['id'])
        estado=projetar({'desfecho':None},por.get(cid,[]))
        if estado.get('desfecho'):
            d['processo']=ESTADOS[estado['desfecho']]
            for p in ps:
                if str(p['candidatura_id'])==cid:p.update(situacao=d['processo'],etapa='Atualização no acompanhamento')
        if por.get(cid):
            d['atualizado_em']=max(e['criado_em'] for e in por[cid])
        envios=[e for e in ativos(por.get(cid,[])) if e['tipo']=='envio_confirmado']
        if envios:d['situacao']='confirmada'
        if d.get('processo') not in ('negativa','contratada','desistencia','congelada','encerrada'):
            for evento in reversed(ativos(por.get(cid,[]))):
                acao = objeto(evento['dados'])
                if acao.get('proximo_passo'):
                    d.update(proximo_passo=acao['proximo_passo'], responsavel_acao=acao.get('responsavel_acao'), prazo_acao=acao.get('prazo_acao'))
                    break
        cs.append(d)
    return cs,ps

class RepositorioAcompanhamento:
    def __init__(self,base):
        self.pool=base.pool

    @staticmethod
    def _proposta_id_da_evidencia(evidencias):
        valor=objeto(evidencias).get('proposta_id')
        try:
            return UUID(str(valor)) if valor else None
        except (TypeError,ValueError):
            return None

    async def _curriculo_pdf_row(self,c,cid,incluir_pdf=False):
        """Localiza somente o currículo que foi usado no envio real.

        A referência histórica nem sempre tem uma linha em
        ``documentos_candidatura`` (há candidaturas importadas manualmente),
        por isso a proposta vinculada pela evidência é a primeira fonte e a
        tabela de documentos funciona como compatibilidade para registros
        mais antigos.
        """
        campos_anexo="""a.nome_arquivo AS arquivo,
            'manual' AS versao,
            a.hash_sha256 AS hash_pdf,
            (octet_length(a.conteudo)>0) AS disponivel"""
        if incluir_pdf:
            campos_anexo+=",a.conteudo AS pdf"
        anexo=await c.fetchrow(f"""SELECT {campos_anexo}
            FROM anexos_candidatura a
            WHERE a.candidatura_id=$1 AND a.tipo='curriculo'""",UUID(str(cid)))
        if anexo:
            return anexo
        campos="""p.preparacao_id::text AS preparacao_id,
            COALESCE(NULLIF(p.conteudo->>'arquivo',''),'curriculo-enviado.pdf') AS arquivo,
            pr.versao::text AS versao,
            COALESCE(NULLIF(p.conteudo->>'pdf_sha256',''),pr.hash_artefato) AS hash_pdf,
            (pr.pdf IS NOT NULL AND octet_length(pr.pdf)>0) AS disponivel"""
        if incluir_pdf:
            campos+=",pr.pdf"
        proposta_id=await c.fetchval('SELECT evidencias FROM candidaturas WHERE id=$1',UUID(str(cid)))
        proposta_id=self._proposta_id_da_evidencia(proposta_id)
        if proposta_id:
            linha=await c.fetchrow(f"""SELECT {campos}
                FROM propostas_candidatura p
                JOIN preparacoes pr ON pr.id=p.preparacao_id
                JOIN candidaturas ca ON ca.id=$2 AND ca.vaga_id=p.oportunidade_id
                WHERE p.id=$1 AND p.modo='real' AND pr.tipo='curriculo'""",proposta_id,UUID(str(cid)))
            if linha:
                return linha
        return await c.fetchrow(f"""SELECT {campos}
            FROM documentos_candidatura d
            JOIN candidaturas ca ON ca.id=d.candidatura_id
            JOIN preparacoes pr ON pr.id=CASE WHEN d.origem ~ '^preparacao:[0-9a-fA-F-]{{36}}$'
                THEN regexp_replace(d.origem,'^preparacao:','')::uuid END
            JOIN propostas_candidatura p ON p.preparacao_id=pr.id AND p.oportunidade_id=ca.vaga_id AND p.modo='real'
            WHERE d.candidatura_id=$1 AND d.tipo='curriculo'
              AND d.origem ~ '^preparacao:[0-9a-fA-F-]{{36}}$'
              AND pr.tipo='curriculo'
            ORDER BY d.criado_em DESC LIMIT 1""",UUID(str(cid)))

    async def _candidatura(self,c,cid):
        await c.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,7602111))',str(cid))
        row=await c.fetchrow('SELECT c.*,v.titulo AS vaga,e.nome AS empresa FROM candidaturas c LEFT JOIN vagas v ON v.id=c.vaga_id LEFT JOIN empresas e ON e.id=v.empresa_id WHERE c.id=$1',UUID(str(cid)))
        if not row:raise ErroAcompanhamento('Candidatura não encontrada.')
        return dict(row)

    async def _inserir(self,c,cid,tipo,dados,chave,data=None,origem='manual',mensagem=None,alvo=None):
        conteudo=codificar({'candidatura':str(cid),'tipo':tipo,'dados':dados,'data':data,'alvo':str(alvo) if alvo else None})
        resumo=sha256(conteudo.encode()).hexdigest()
        anterior=await c.fetchrow('SELECT * FROM eventos_acompanhamento WHERE chave=$1',chave)
        if anterior:
            if anterior['resumo_sha256']!=resumo:raise ErroAcompanhamento('Esta operação já foi usada com outro conteúdo.')
            return dict(anterior)
        row=await c.fetchrow('''INSERT INTO eventos_acompanhamento(id,candidatura_id,tipo,dados,data_fato,origem,mensagem_id,compensacao_de,chave,resumo_sha256)
            VALUES($1,$2,$3,$4::jsonb,$5,$6,$7,$8,$9,$10) RETURNING *''',
            uuid4(),UUID(str(cid)),tipo,codificar(dados),data,origem,UUID(str(mensagem)) if mensagem else None,UUID(str(alvo)) if alvo else None,chave,resumo)
        return dict(row)

    async def consultar(self,cid):
        async with self.pool.acquire() as c,c.transaction(isolation='repeatable_read',readonly=True):
            cand=await c.fetchrow('SELECT c.id::text,c.evidencias,c.situacao,v.titulo AS vaga,e.nome AS empresa FROM candidaturas c LEFT JOIN vagas v ON v.id=c.vaga_id LEFT JOIN empresas e ON e.id=v.empresa_id WHERE c.id=$1',UUID(cid))
            if not cand:raise ErroAcompanhamento('Candidatura não encontrada.')
            eventos=await eventos_conexao(c,cid)
            agenda=await c.fetch('SELECT * FROM compromissos WHERE candidatura_id=$1 ORDER BY inicio',UUID(cid))
            refs=await c.fetch('SELECT * FROM referencias_acompanhamento WHERE candidatura_id=$1',UUID(cid))
            documentos=await c.fetch('''SELECT id::text,tipo,versao,origem,criado_em
                FROM documentos_candidatura WHERE candidatura_id=$1 ORDER BY criado_em DESC''',UUID(cid))
            curriculo_pdf=await self._curriculo_pdf_row(c,cid,incluir_pdf=False)
            ms=await c.fetch('''SELECT m.id::text,m.assunto,m.remetente,m.criado_em,a.situacao,a.motivo
                FROM mensagens_acompanhamento a JOIN mensagens m ON m.id=a.mensagem_id WHERE a.candidatura_id=$1 ORDER BY m.criado_em DESC''',UUID(cid))
        anulados={str(e['compensacao_de']) for e in eventos if e['compensacao_de']}
        evidencia=objeto(cand['evidencias'])
        referencia_cerebro={}
        for chave in ('codigo','data','envio','versao','origem','caminho','arquivo','registro_sha256','validacao_sha256','pdf_sha256','linha_sha256'):
            valor=evidencia.get(chave)
            if valor not in (None,''):referencia_cerebro[chave]=str(valor)
        if 'pdf_sha256' not in referencia_cerebro and evidencia.get('hash_pdf'):
            referencia_cerebro['pdf_sha256']=str(evidencia['hash_pdf'])
        referencia_pdf={
            'disponivel':bool(curriculo_pdf and curriculo_pdf['disponivel']),
        }
        if curriculo_pdf:
            referencia_pdf.update({
                'arquivo':str(curriculo_pdf['arquivo']),
                'versao':str(curriculo_pdf['versao']) if curriculo_pdf['versao'] is not None else None,
                'hash':str(curriculo_pdf['hash_pdf']) if curriculo_pdf['hash_pdf'] else None,
            })
        return {'candidatura':dict(cand),'revisao':max((e['sequencia'] for e in eventos),default=0),
            'eventos':[{**converter(e),'revertido':str(e['id']) in anulados} for e in eventos],
            'agenda':[converter(a) for a in projetar_compromissos(agenda,eventos)],'referencias':[converter(x) for x in refs],
            'documentos':[converter(x) for x in documentos],'referencia_cerebro':referencia_cerebro,
            'curriculo_pdf':referencia_pdf,
            'mensagens':[converter(x) for x in ms]}

    async def curriculo_pdf(self,cid):
        async with self.pool.acquire() as c,c.transaction(isolation='repeatable_read',readonly=True):
            linha=await self._curriculo_pdf_row(c,cid,incluir_pdf=True)
        if not linha or not linha['disponivel'] or not linha['pdf']:
            raise ErroAcompanhamento('O PDF do currículo enviado não está disponível nesta candidatura.')
        return bytes(linha['pdf'])

    async def anexar_curriculo_manual(self,cid,pdf):
        cid=UUID(str(cid))
        if not isinstance(pdf,(bytes,bytearray)) or not pdf.startswith(b'%PDF-'):
            raise ErroAcompanhamento('Anexe um arquivo PDF válido.')
        if len(pdf)>10*1024*1024:
            raise ErroAcompanhamento('O currículo PDF deve ter no máximo 10 MB.')
        pdf=bytes(pdf);digest=sha256(pdf).hexdigest()
        async with self.pool.acquire() as c,c.transaction():
            cand=await c.fetchrow('SELECT evidencias FROM candidaturas WHERE id=$1 FOR UPDATE',cid)
            if not cand:raise ErroAcompanhamento('Candidatura não encontrada.')
            evidencia=objeto(cand['evidencias'])
            if evidencia.get('modo')!='registro_profissional_manual':
                raise ErroAcompanhamento('O currículo só pode ser anexado em candidaturas cadastradas manualmente.')
            existente=await c.fetchrow('SELECT id::text,hash_sha256 FROM anexos_candidatura WHERE candidatura_id=$1 AND tipo=\'curriculo\'',cid)
            if existente:
                if existente['hash_sha256']!=digest:
                    raise ErroAcompanhamento('Esta candidatura já possui um currículo anexado.')
                return {'id':str(existente['id']),'hash_sha256':digest,'idempotente':True}
            anexo=uuid4()
            await c.execute('''INSERT INTO anexos_candidatura(id,candidatura_id,tipo,nome_arquivo,conteudo,hash_sha256)
                VALUES($1,$2,'curriculo',$3,$4,$5)''',anexo,cid,'curriculo-manual.pdf',pdf,digest)
            novas_evidencias={**evidencia,'pdf_sha256':digest,'pdf_nome':'curriculo-manual.pdf','pdf_origem':'anexo_manual'}
            await c.execute('UPDATE candidaturas SET evidencias=$1,atualizado_em=now() WHERE id=$2',codificar(novas_evidencias),cid)
            await self._inserir(c,cid,'anotacao',{
                'descricao':'Currículo PDF anexado ao cadastro manual',
                'arquivo':'curriculo-manual.pdf','pdf_sha256':digest,
            },'anexo-curriculo:'+str(cid)+':'+digest)
        return {'id':str(anexo),'arquivo':'curriculo-manual.pdf','hash_sha256':digest,'anexado':True}

    async def pendencias(self):
        async with self.pool.acquire() as c:
            rows=await c.fetch('''SELECT m.id::text,m.assunto,m.remetente,m.conteudo,m.criado_em,a.motivo
                FROM mensagens_acompanhamento a JOIN mensagens m ON m.id=a.mensagem_id
                WHERE a.situacao='pendente' ORDER BY m.criado_em DESC''')
        return [converter(x) for x in rows]

    async def comandar(self,d):
        acao=d.get('acao','evento')
        chave=texto(d.get('chave',''),120,True)
        cid=str(UUID(d['candidatura_id']))
        async with self.pool.acquire() as c,c.transaction():
            cand=await self._candidatura(c,cid)
            anterior=await c.fetchrow('SELECT * FROM eventos_acompanhamento WHERE chave=$1',cid+':'+chave)
            if anterior:
                # O corpo original, inclusive revisão, deve ser idêntico numa repetição.
                if objeto(anterior['dados']).get('_pedido')!=d:raise ErroAcompanhamento('Operação repetida com conteúdo diferente.')
                return {'id':str(anterior['id']),'idempotente':True}
            eventos=await eventos_conexao(c,cid)
            revisao=max((e['sequencia'] for e in eventos),default=0)
            if d.get('revisao')!=revisao:raise ErroAcompanhamento('A candidatura mudou. Atualize antes de salvar.')
            dados={'_pedido':d}
            data=data_fato(d.get('data_fato'))
            tipo=d.get('tipo')
            if acao=='evento':
                if tipo not in TIPOS-{'cadastro','entrevista_agendada','entrevista_reagendada','entrevista_cancelada'}:raise ErroAcompanhamento('Tipo de atualização inválido.')
                dados.update(descricao=texto(d.get('descricao',''),2000,True),
                    percepcao=texto(d.get('percepcao',''),4000),retorno_recebido=texto(d.get('retorno_recebido',''),4000),
                    proximo_passo=texto(d.get('proximo_passo',''),1000))
                dados.update(campos_proxima_acao(d,dados['proximo_passo']))
                if tipo=='entrevista_realizada':
                    if not data:raise ErroAcompanhamento('Informe a data da entrevista realizada.')
                    compromissos=await c.fetch('SELECT * FROM compromissos WHERE candidatura_id=$1',UUID(cid))
                    aid=validar_entrevista_realizada(compromissos,eventos,d.get('compromisso_id'))
                    if aid:dados['compromisso_id']=aid
                evento=await self._inserir(c,cid,tipo,dados,cid+':'+chave,data)
            elif acao=='desfazer':
                alvo=next((e for e in ativos(eventos) if str(e['id'])==d.get('evento_id')),None)
                if not alvo or alvo['origem']=='agenda' or alvo['tipo']=='cadastro':raise ErroAcompanhamento('Atualização não reversível por esta ação.')
                dados['descricao']=texto(d.get('descricao',''),2000,True)
                evento=await self._inserir(c,cid,'correcao',dados,cid+':'+chave,alvo=alvo['id'])
                identificacao=objeto(alvo['dados'])
                if identificacao.get('_pedido',{}).get('acao')=='referencia':
                    await c.execute('DELETE FROM referencias_acompanhamento WHERE candidatura_id=$1 AND remetente=$2 AND protocolo=$3',
                        UUID(cid),identificacao['remetente'],identificacao['protocolo'])
                vinculo=objeto(alvo['dados']).get('vinculo_id')
                if vinculo:
                    await c.execute("UPDATE vinculos_registros SET confianca='revogada' WHERE id=$1",UUID(vinculo))
                    mid=objeto(alvo['dados'])['mensagem_id']
                    origens=await origens_mensagem(c,mid)
                    versoes={str(x['id']) for x in await c.fetch('SELECT id FROM mensagens WHERE registro_origem_id=ANY($1::uuid[])',origens)}
                    for derivado in ativos(eventos):
                        if str(derivado['mensagem_id']) in versoes:
                            await self._inserir(c,cid,'correcao',{'descricao':'Associação desfeita pelo titular'},
                                'revogar:'+str(derivado['id']),origem='manual',alvo=derivado['id'])
                    await c.execute("""UPDATE mensagens_acompanhamento SET situacao='revertida',motivo='Associação desfeita',atualizado_em=now()
                        WHERE mensagem_id IN (SELECT id FROM mensagens WHERE registro_origem_id=ANY($1::uuid[]))""",origens)
                if alvo['mensagem_id']:
                    await c.execute("""UPDATE mensagens_acompanhamento SET situacao='revertida',motivo='Correção pelo titular',atualizado_em=now()
                        WHERE mensagem_id IN (SELECT id FROM mensagens WHERE registro_origem_id=ANY($1::uuid[]))""",await origens_mensagem(c,alvo['mensagem_id']))
            elif acao=='referencia':
                remetente=texto(d.get('remetente',''),254,True).casefold()
                protocolo=texto(d.get('protocolo',''),100,True).casefold()
                if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',remetente) or not re.fullmatch(r'[\w-]{6,100}',protocolo):raise ErroAcompanhamento('Confira o remetente e o protocolo exato.')
                outra=await c.fetchrow('SELECT * FROM referencias_acompanhamento WHERE remetente=$1 AND protocolo=$2',remetente,protocolo)
                if outra and str(outra['candidatura_id'])!=cid:raise ErroAcompanhamento('Esta referência já pertence a outra candidatura.')
                if outra:raise ErroAcompanhamento('Esta identificação já está registrada nesta candidatura.')
                await c.execute('INSERT INTO referencias_acompanhamento(id,candidatura_id,remetente,protocolo) VALUES($1,$2,$3,$4) ON CONFLICT(remetente,protocolo) DO NOTHING',uuid4(),UUID(cid),remetente,protocolo)
                dados.update(descricao='Identificação de processo registrada pelo titular',remetente=remetente,protocolo=protocolo)
                evento=await self._inserir(c,cid,'anotacao',dados,cid+':'+chave)
            elif acao=='associar':
                mid=UUID(d['mensagem_id'])
                m=await c.fetchrow("SELECT * FROM mensagens WHERE id=$1",mid)
                if not m:raise ErroAcompanhamento('Mensagem não encontrada.')
                origens=await origens_mensagem(c,mid)
                # Vínculo humano explícito. Corrigir associação requer desfazer seu evento.
                existentes=await c.fetch('''SELECT entidade_id FROM vinculos_registros WHERE registro_origem_id=ANY($1::uuid[])
                    AND tipo_entidade='candidatura' AND confianca='confirmada_pelo_usuario' ''',origens)
                if any(str(x['entidade_id'])!=cid for x in existentes):raise ErroAcompanhamento('Mensagem já vinculada a outra candidatura; revise a associação existente.')
                if existentes:raise ErroAcompanhamento('Mensagem já associada a esta candidatura.')
                vinculo=uuid5(NAMESPACE_URL,'acompanhamento-vinculo:'+str(mid)+':'+cid)
                await c.execute("""INSERT INTO vinculos_registros(id,registro_origem_id,tipo_entidade,entidade_id,confianca,criado_em)
                    VALUES($1,$2,'candidatura',$3,'confirmada_pelo_usuario',now()) ON CONFLICT(id) DO UPDATE SET confianca='confirmada_pelo_usuario'""",vinculo,m['registro_origem_id'],UUID(cid))
                await c.execute("""DELETE FROM mensagens_acompanhamento WHERE situacao IN ('pendente','revertida') AND
                    mensagem_id IN (SELECT id FROM mensagens WHERE registro_origem_id=ANY($1::uuid[]))""",origens)
                dados.update(descricao='Mensagem associada pelo titular',mensagem_id=str(mid),vinculo_id=str(vinculo))
                evento=await self._inserir(c,cid,'anotacao',dados,cid+':'+chave)
            else:raise ErroAcompanhamento('Ação inválida.')
            return {'id':str(evento['id']),'revisao':evento['sequencia']}

    async def cadastrar(self,d):
        chave=texto(d.get('chave',''),120,True)
        empresa=texto(d.get('empresa',''),180,True);vaga=texto(d.get('vaga',''),250,True)
        data=data_fato(d.get('data_fato'))
        origem,prefixo=origem_candidatura(d.get('origem'))
        evidencia=texto(d.get('evidencia',''),4000)
        if not data:raise ErroAcompanhamento('Informe a data do fato da candidatura.')
        cid=uuid5(NAMESPACE_URL,'luna-cadastro-manual:'+chave)
        async with self.pool.acquire() as c,c.transaction():
            await c.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,7602111))',str(cid))
            existente=await c.fetchrow('SELECT dados FROM eventos_acompanhamento WHERE chave=$1','cadastro:'+chave)
            if existente:
                if objeto(existente['dados']).get('_pedido')!=d:raise ErroAcompanhamento('Cadastro repetido com outros dados.')
                return {'id':str(cid),'idempotente':True}
            await c.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,7602111))','luna-cadastro-codigo:'+prefixo)
            registros=await c.fetch('SELECT evidencias FROM candidaturas')
            codigo=proximo_codigo(prefixo,[objeto(r['evidencias']).get('codigo') for r in registros])
            eid,vid=uuid4(),uuid4()
            await c.execute('INSERT INTO empresas(id,nome,criado_em) VALUES($1,$2,now())',eid,empresa)
            await c.execute('INSERT INTO vagas(id,empresa_id,titulo,origem,criado_em,atualizado_em) VALUES($1,$2,$3,$4,now(),now())',vid,eid,vaga,origem)
            dados_evidencias={'modo':'registro_profissional_manual','codigo':codigo,'data':data.isoformat(),'origem':origem}
            if evidencia:dados_evidencias['evidencia']=evidencia
            await c.execute("""INSERT INTO candidaturas(id,vaga_id,situacao,evidencias,criado_em,atualizado_em)
                VALUES($1,$2,'descoberta',$3,now(),now())""",cid,vid,codificar(dados_evidencias))
            await c.execute("INSERT INTO processos_seletivos(id,candidatura_id,situacao,criado_em,atualizado_em) VALUES($1,$2,'aguardando',now(),now())",uuid4(),cid)
            await self._inserir(c,cid,'cadastro',{'descricao':'Registro manual pelo titular','codigo':codigo,'origem':origem,'_pedido':d},'cadastro:'+chave,data=data)
            if evidencia:
                await self._inserir(c,cid,'envio_confirmado',{'descricao':evidencia,'evidencia':evidencia,'codigo':codigo,'origem':origem,'_pedido':d},'cadastro-envio:'+chave,data=data)
        return {'id':str(cid),'codigo':codigo,'origem':origem,'envio_confirmado':bool(evidencia)}

    async def editar_cadastro(self,d):
        chave=texto(d.get('chave',''),120,True)
        cid=str(UUID(d['candidatura_id']))
        data=data_fato(d.get('data_fato'))
        origem,prefixo=origem_candidatura(d.get('origem'))
        if not data:raise ErroAcompanhamento('Informe a data do fato da candidatura.')
        chave_evento=cid+':edicao-cadastro:'+chave
        async with self.pool.acquire() as c,c.transaction():
            cand=await self._candidatura(c,cid)
            eventos=await eventos_conexao(c,cid)
            revisao=max((e['sequencia'] for e in eventos),default=0)
            if d.get('revisao')!=revisao:raise ErroAcompanhamento('A candidatura mudou. Atualize antes de salvar.')
            anterior=await c.fetchrow('SELECT * FROM eventos_acompanhamento WHERE chave=$1',chave_evento)
            if anterior:
                if objeto(anterior['dados']).get('_pedido')!=d:raise ErroAcompanhamento('Esta edição já foi usada com outros dados.')
                dados_anterior=objeto(anterior['dados'])
                return {'id':str(cid),'codigo':dados_anterior.get('codigo'),'origem':dados_anterior.get('origem'),
                    'data_fato':str(anterior['data_fato']) if anterior.get('data_fato') else None,'idempotente':True}
            evidencias=objeto(cand.get('evidencias'))
            if evidencias.get('modo')!='registro_profissional_manual':raise ErroAcompanhamento('Somente candidaturas adicionadas manualmente podem ser editadas aqui.')
            data_anterior=str(evidencias.get('data') or '')
            origem_anterior=str(evidencias.get('origem') or '')
            codigo_anterior=str(evidencias.get('codigo') or '')
            encontrado=re.fullmatch(r'([A-Z]{2,6})-\d+',codigo_anterior)
            prefixo_anterior=encontrado.group(1) if encontrado else None
            for bloqueio in sorted({prefixo,prefixo_anterior} - {None}):
                await c.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,7602111))','luna-cadastro-codigo:'+bloqueio)
            codigo=codigo_anterior if prefixo_anterior==prefixo and codigo_anterior else None
            if not codigo:
                registros=await c.fetch('SELECT evidencias FROM candidaturas')
                codigos=[objeto(r['evidencias']).get('codigo') for r in registros]
                historicos=await c.fetch("SELECT dados FROM eventos_acompanhamento WHERE tipo='correcao'")
                for registro in historicos:
                    dados_historico=objeto(registro['dados'])
                    codigos.extend(dados_historico.get(campo) for campo in ('codigo','codigo_anterior'))
                codigo=proximo_codigo(prefixo,codigos)
            alteracoes={}
            if data_anterior!=data.isoformat():alteracoes['data_fato']={'anterior':data_anterior or None,'novo':data.isoformat()}
            if origem_anterior!=origem:alteracoes['origem']={'anterior':origem_anterior or None,'novo':origem}
            if codigo_anterior!=codigo:alteracoes['codigo']={'anterior':codigo_anterior or None,'novo':codigo}
            if not alteracoes:return {'id':str(cid),'codigo':codigo,'origem':origem,'data_fato':data.isoformat(),'sem_alteracao':True}
            novas_evidencias={**evidencias,'codigo':codigo,'data':data.isoformat(),'origem':origem}
            await c.execute('UPDATE vagas SET origem=$1,atualizado_em=now() WHERE id=$2',origem,cand['vaga_id'])
            await c.execute('UPDATE candidaturas SET evidencias=$1,atualizado_em=now() WHERE id=$2',codificar(novas_evidencias),UUID(cid))
            dados={'descricao':'Dados da candidatura manual atualizados','escopo':'cadastro_manual','alteracoes':alteracoes,
                'codigo_anterior':codigo_anterior or None,'codigo':codigo,'origem':origem,'_pedido':d}
            evento=await self._inserir(c,cid,'correcao',dados,chave_evento,data=data)
        return {'id':str(cid),'codigo':codigo,'origem':origem,'data_fato':data.isoformat(),'alterado':True,'evento_id':str(evento['id'])}

    async def entrevista(self,d):
        cid=str(UUID(d['candidatura_id']));chave=texto(d.get('chave',''),120,True)
        async with self.pool.acquire() as c,c.transaction():
            await c.execute('SELECT pg_advisory_xact_lock(7602101)')
            await self._candidatura(c,cid)
            anterior=await c.fetchrow('SELECT * FROM eventos_acompanhamento WHERE chave=$1',cid+':agenda:'+chave)
            if anterior:
                if objeto(anterior['dados']).get('_pedido')!=d:raise ErroAcompanhamento('Operação repetida com outro conteúdo.')
                return {'id':objeto(anterior['dados'])['compromisso_id'],'idempotente':True}
            evs=await eventos_conexao(c,cid)
            if d.get('revisao')!=max((e['sequencia'] for e in evs),default=0):raise ErroAcompanhamento('A candidatura mudou. Atualize antes de salvar.')
            aid=UUID(d['id']) if d.get('id') else uuid4()
            atual=await c.fetchrow('SELECT * FROM compromissos WHERE id=$1 FOR UPDATE',aid)
            if d.get('id') and (not atual or str(atual['candidatura_id'])!=cid):raise ErroAcompanhamento('Compromisso não pertence à candidatura.')
            if atual and projetar_compromissos([atual],evs)[0]['situacao']=='realizado':raise ErroAcompanhamento('Entrevista já realizada. Corrija o registro da realização antes de alterar o compromisso.')
            if atual and atual['situacao']=='cancelado':raise ErroAcompanhamento('Compromisso já cancelado; crie um novo.')
            dados={'_pedido':d,'compromisso_id':str(aid)}
            if d.get('acao')=='cancelar':
                if not atual:raise ErroAcompanhamento('Compromisso não encontrado.')
                await c.execute("UPDATE compromissos SET situacao='cancelado' WHERE id=$1",aid)
                await c.execute("UPDATE lembretes SET situacao='cancelado' WHERE compromisso_id=$1",aid)
                tipo='entrevista_cancelada';dados['descricao']='Entrevista cancelada'
                dados.update(inicio=atual['inicio'].isoformat(),fim=atual['fim'].isoformat(),titulo=atual['titulo'])
            else:
                inicio=datetime.fromisoformat(d['inicio'].replace('Z','+00:00'));fim=datetime.fromisoformat(d['fim'].replace('Z','+00:00'))
                if not inicio.tzinfo or not fim.tzinfo or fim<=inicio:raise ErroAcompanhamento('Confira horários e fuso.')
                if await c.fetchval("SELECT 1 FROM compromissos WHERE id<>$3 AND situacao<>'cancelado' AND inicio<$2 AND fim>$1",inicio,fim,aid):raise ErroAcompanhamento('Existe compromisso nesse intervalo.')
                titulo=texto(d.get('titulo',''),200,True)
                detalhes={k:texto(d.get(k,''),1000) for k in ('etapa','modalidade','local','participantes')}
                tipo_compromisso=d.get('tipo_compromisso',objeto(atual['detalhes_entrevista']).get('tipo_compromisso','entrevista') if atual else 'entrevista')
                if tipo_compromisso not in ('entrevista','teste','prazo','outro'):raise ErroAcompanhamento('Tipo de compromisso inválido.')
                detalhes['tipo_compromisso']=tipo_compromisso
                if detalhes['local'].startswith(('javascript:','data:')):raise ErroAcompanhamento('Local ou link inválido.')
                await c.execute("""INSERT INTO compromissos(id,titulo,inicio,fim,situacao,convite,criado_em,candidatura_id,detalhes_entrevista)
                    VALUES($1,$2,$3,$4,'confirmado','manual',now(),$5,$6::jsonb)
                    ON CONFLICT(id) DO UPDATE SET titulo=$2,inicio=$3,fim=$4,detalhes_entrevista=$6::jsonb""",aid,titulo,inicio,fim,UUID(cid),codificar(detalhes))
                for minutos in (1440,120,30):
                    await c.execute("""INSERT INTO lembretes(id,compromisso_id,antecedencia_minutos,instante,situacao)
                        VALUES($1,$2,$3,$4,'pendente') ON CONFLICT(compromisso_id,antecedencia_minutos)
                        DO UPDATE SET instante=EXCLUDED.instante,situacao='pendente'""",uuid5(NAMESPACE_URL,f'luna-lembrete:{aid}:{minutos}'),aid,minutos,inicio-timedelta(minutes=minutos))
                tipo='entrevista_reagendada' if atual else 'entrevista_agendada'
                dados.update(descricao=titulo,inicio=inicio.isoformat(),fim=fim.isoformat(),**detalhes)
            await self._inserir(c,cid,tipo,dados,cid+':agenda:'+chave,origem='agenda')
            return {'id':str(aid),'situacao':'cancelado' if d.get('acao')=='cancelar' else 'confirmado'}
