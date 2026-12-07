"""Outbox no PostgreSQL: aprovação vinculada a um conteúdo imutável."""
from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL
from hashlib import sha256
import asyncio
from html import escape

from luna_carreiras.inteligencia.repositorio import RepositorioInteligencia,publico,codificar,decodificar
from luna_carreiras.comunicacao.regras import assinatura,verificar,validar_confirmacao,NOME_PDF,recibo_publico


def serializar(linha):
    p=publico(linha)
    for k in ('bloqueios','recibo'):p[k]=decodificar(p.get(k),[] if k=='bloqueios' else None)
    return p


class Comunicacao:
    def __init__(self,base):
        self.base=base;self.pool=base.pool;self.r=RepositorioInteligencia(base)

    async def capacidade(self):
        async with self.pool.acquire() as b:
            l=await b.fetchrow("SELECT * FROM capacidade_comunicacao WHERE id='zoho'")
        if not l or (datetime.now(timezone.utc)-l['verificada_em']).total_seconds()>900:
            return {'envio_permitido':False,'motivo':'Verificação do executor de comunicação pendente ou desatualizada.'}
        return {**decodificar(l['dados'],{}),'verificada_em':l['verificada_em'].isoformat()}

    async def registrar_capacidade(self,dados):
        async with self.pool.acquire() as b:
            await b.execute("INSERT INTO capacidade_comunicacao(id,dados) VALUES('zoho',$1::jsonb) ON CONFLICT(id) DO UPDATE SET dados=EXCLUDED.dados,verificada_em=now()",codificar(dados))

    async def listar(self,oid,ensaio=''):
        UUID(oid)
        if ensaio:
            from luna_carreiras.inteligencia.experiencia import ensaio as obter_ensaio
            e=await obter_ensaio(self.r,ensaio)
            if e['oportunidade_id']!=oid:raise ValueError('Ensaio fora da vaga.')
        async with self.pool.acquire() as b:
            linhas=await b.fetch("SELECT * FROM propostas_candidatura WHERE oportunidade_id=$1 AND (($2::uuid IS NULL AND modo='real') OR ensaio_id=$2) ORDER BY criada_em DESC LIMIT 30",UUID(oid),UUID(ensaio) if ensaio else None)
            eventos=await b.fetch("SELECT e.* FROM eventos_candidatura e JOIN propostas_candidatura p ON p.id=e.proposta_id WHERE p.oportunidade_id=$1 AND (($2::uuid IS NULL AND p.modo='real') OR p.ensaio_id=$2) ORDER BY e.id DESC LIMIT 100",UUID(oid),UUID(ensaio) if ensaio else None)
            respostas=await b.fetch("SELECT r.proposta_id,r.natureza,m.id,m.assunto,m.criado_em FROM respostas_candidatura r JOIN mensagens m ON m.id=r.mensagem_id JOIN propostas_candidatura p ON p.id=r.proposta_id WHERE p.oportunidade_id=$1 AND p.modo='real' ORDER BY r.criada_em DESC LIMIT 20",UUID(oid)) if not ensaio else []
        from luna_carreiras.comunicacao.homologacao import HomologacaoZoho
        return {'itens':[serializar(l) for l in linhas],'eventos':[publico(l) for l in eventos],
                'respostas':[publico(l) for l in respostas],'capacidade':await self.capacidade(),
                'teste_zoho':await HomologacaoZoho(self.base).ultimo()}

    async def obter(self,pid,b=None):
        if b:l=await b.fetchrow('SELECT * FROM propostas_candidatura WHERE id=$1 FOR UPDATE',UUID(pid))
        else:
            async with self.pool.acquire() as c:l=await c.fetchrow('SELECT * FROM propostas_candidatura WHERE id=$1',UUID(pid))
        if not l:raise ValueError('Revisão não encontrada.')
        return serializar(l)

    async def evento(self,b,pid,evento,dados=None):
        await b.execute('INSERT INTO eventos_candidatura(proposta_id,evento,dados) VALUES($1,$2,$3::jsonb)',UUID(str(pid)),evento,codificar(dados or {}))
        await self.base._auditar_conexao(b,'candidatura_'+evento,'comunicacao','registrado',f'proposta={pid};sem_conteudo_pessoal_no_log')

    async def preparar(self,dados):
        oid=str(dados['oportunidade_id']);p=await self.r.preparacao(str(dados['preparacao_id']));v=await self.r.oportunidade(oid)
        if p['tipo']!='curriculo' or p['oportunidade_id']!=oid:raise ValueError('Selecione o currículo desta vaga.')
        ensaio=str(dados.get('ensaio') or '');modo='ensaio' if ensaio else 'real'
        m=decodificar(v.get('metadados'),{});v['metadados']=m
        justificativa=dados.get('justificativa_estrategica')
        if justificativa is not None and (not isinstance(justificativa,dict) or set(justificativa)-{'motivo','origem_id'}):raise ValueError('Justificativa inválida.')
        cap=await self.capacidade();bloqueios=verificar(v,p,cap,justificativa=justificativa)
        cenario=str(dados.get('cenario','sucesso'))
        if ensaio:
            from luna_carreiras.inteligencia.experiencia import ensaio as obter_ensaio
            e=await obter_ensaio(self.r,ensaio)
            if e['oportunidade_id']!=oid:raise ValueError('Ensaio fora da vaga.')
            if cenario not in {'sucesso','timeout','captcha','mfa','destinatario_invalido','dado_nao_comprovado','interrupcao'}:raise ValueError('Cenário inválido.')
            bloqueios=[] if e['material_revisado'] else ['Conclua a revisão do currículo neste ensaio.']
            if cenario=='destinatario_invalido':bloqueios.append('Destinatário de teste sem verificação; confirmação bloqueada.')
            if cenario=='dado_nao_comprovado':bloqueios.append('Dado obrigatório sem comprovação; confirmação bloqueada.')
        else:
            # Os hashes das fontes profissionais selecionadas continuam disponíveis e atuais.
            try:
                perfil=await self.r.perfil();atuais={str(d['origem_id']) for d in perfil.documentos.values()}
                fontes=p.get('fontes') or []
                if not fontes or any(f.get('origem_id') and str(f['origem_id']) not in atuais for f in fontes):bloqueios.append('Currículo fundamentado em versão antiga do Cérebro; revise o material atualizado.')
                from luna_carreiras.inteligencia.perfil import CAMINHO_MODELO
                import re
                enderecos=re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',perfil.documentos[CAMINHO_MODELO]['conteudo'])
                if cap.get('remetente','').lower() not in {e.lower() for e in enderecos}:bloqueios.append('Remetente Zoho não corresponde ao contato profissional do currículo oficial.')
            except ValueError:bloqueios.append('Sincronização profissional precisa ser atualizada antes do envio.')
        canal='email' if ensaio or (m.get('contato_verificado') and m.get('contato_profissional')) else 'portal_manual'
        if canal=='portal_manual':bloqueios.append('Portal sem permissão de automação comprovada. Continue pessoalmente no anúncio oficial; pare em CAPTCHA ou MFA.')
        resumo=str((p.get('conteudo') or {}).get('resumo') or '').strip()
        if not resumo and not ensaio:bloqueios.append('Resumo factual do currículo indisponível.')
        corpo=f"Olá,\n\nTenho interesse na oportunidade de {v['titulo']} na {v['empresa']}.\n\n{resumo}\n\nEncaminho meu currículo para sua avaliação.\n\nAtenciosamente,\n"
        conteudo={'empresa':v['empresa'],'vaga':v['titulo'],'origem':v['url_canonica'],'hash_anuncio':v['hash_fonte'],
            'preparacao_id':p['id'],'versao_curriculo':p['versao'],'arquivo':NOME_PDF,
            'pdf_sha256':sha256(bytes(p.get('pdf') or b'')).hexdigest(),'fontes':p.get('fontes',[]),
            'remetente':'simulacao@example.invalid' if ensaio else cap.get('remetente',''),
            'destinatario':'homologacao@example.invalid' if ensaio else m.get('contato_profissional',''),
            'assunto':('ENSAIO SEM ENVIO — ' if ensaio else '')+f"Candidatura — {v['titulo']} — Ana Costa",
            'corpo':corpo,'assinatura_html':'<p>Simulação interna. Nenhuma mensagem externa.</p>' if ensaio else cap.get('assinatura_html',''),
            'canal':canal,'modo':modo,'cenario':cenario if ensaio else None,'justificativa_estrategica':justificativa if not ensaio else None,
            'aviso':'Dados do canal e aceitação fictícios para ensaio interno; não representam contato com a empresa.' if ensaio else 'Confirmação autoriza somente esta mensagem e o upload deste PDF ao Zoho; não comprova entrega ao destinatário.'}
        digest=assinatura(conteudo);agora=datetime.now(timezone.utc);pid=uuid4()
        async with self.pool.acquire() as b,b.transaction():
            await b.execute('SELECT pg_advisory_xact_lock(hashtext($1))','luna-proposta-'+oid)
            # Reabrir não cria outra versão; inclusive após confirmação ou resultado incerto.
            existente=await b.fetchrow("SELECT * FROM propostas_candidatura WHERE oportunidade_id=$1 AND modo=$2 AND ensaio_id IS NOT DISTINCT FROM $3 AND resumo_sha256=$4 AND bloqueios=$5::jsonb AND (situacao<>'revisao' OR expira_em>now()) AND situacao NOT IN ('cancelada','autorizacao_expirada','falha_antes_envio','falha_rejeitada') ORDER BY criada_em DESC LIMIT 1",UUID(oid),modo,UUID(ensaio) if ensaio else None,digest,codificar(bloqueios))
            if existente:return serializar(existente)
            if not ensaio:
                duplicada=await self.duplicada(b,oid)
                if duplicada:bloqueios.append('Possível candidatura anterior ou resultado externo pendente. Confira o histórico; novo envio bloqueado.')
            versao=1+await b.fetchval('SELECT coalesce(max(versao),0) FROM propostas_candidatura WHERE oportunidade_id=$1 AND modo=$2',UUID(oid),modo)
            l=await b.fetchrow("INSERT INTO propostas_candidatura(id,oportunidade_id,preparacao_id,ensaio_id,modo,canal,versao,conteudo,resumo_sha256,bloqueios,desafio,expira_em) VALUES($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,$10::jsonb,$11,$12) RETURNING *",pid,UUID(oid),UUID(p['id']),UUID(ensaio) if ensaio else None,modo,canal,versao,codificar(conteudo),digest,codificar(bloqueios),uuid4(),agora+timedelta(minutes=15))
            await self.evento(b,pid,'revisao_preparada',{'modo':modo,'versao':versao,'bloqueios':len(bloqueios)})
        return serializar(l)

    async def duplicada(self,b,oid,excluir=None):
        anterior=await b.fetchval("SELECT EXISTS(SELECT 1 FROM candidaturas c JOIN vagas v ON v.id=c.vaga_id JOIN empresas e ON e.id=v.empresa_id JOIN oportunidades o ON o.id=$1 WHERE c.vaga_id=o.id OR (lower(e.nome)=lower(o.empresa) AND lower(v.titulo)=lower(o.titulo)))",UUID(oid))
        ativa=await b.fetchval("SELECT EXISTS(SELECT 1 FROM propostas_candidatura WHERE oportunidade_id=$1 AND modo='real' AND situacao IN ('aprovada','executando','resultado_incerto','aceita_provedor') AND ($2::uuid IS NULL OR id<>$2))",UUID(oid),UUID(excluir) if excluir else None)
        return anterior or ativa

    async def conferir_real(self,p):
        """Sem efeito externo: revalida currículo, política, credencial e anúncio oficial."""
        c=p['conteudo'];v=await self.r.oportunidade(p['oportunidade_id']);v['metadados']=decodificar(v.get('metadados'),{})
        if not c.get('corpo','').rstrip().endswith('Atenciosamente,'):raise ValueError('Prepare outra revisão com o fechamento aprovado no protocolo.')
        material=await self.r.preparacao(p['preparacao_id']);cap=await self.capacidade()
        bloqueios=verificar(v,material,cap,justificativa=c.get('justificativa_estrategica'))
        if bloqueios:raise ValueError('Condições de envio mudaram; prepare uma nova revisão.')
        if assinatura(c)!=p['resumo_sha256'] or sha256(bytes(material['pdf'])).hexdigest()!=c['pdf_sha256']:raise ValueError('Material mudou.')
        if v['hash_fonte']!=c['hash_anuncio'] or v['metadados'].get('contato_profissional')!=c['destinatario']:raise ValueError('Anúncio ou destinatário mudou.')
        if cap.get('remetente')!=c['remetente'] or cap.get('assinatura_html')!=c['assinatura_html']:raise ValueError('Conta ou assinatura mudou.')
        perfil=await self.r.perfil();atuais={str(d['origem_id']) for d in perfil.documentos.values()}
        if not c['fontes'] or any(f.get('origem_id') and str(f['origem_id']) not in atuais for f in c['fontes']):raise ValueError('Fontes profissionais mudaram.')
        from luna_carreiras.inteligencia.perfil import CAMINHO_MODELO
        import re
        enderecos=re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',perfil.documentos[CAMINHO_MODELO]['conteudo'])
        if c['remetente'].lower() not in {e.lower() for e in enderecos}:raise ValueError('Remetente fora da identidade profissional comprovada.')
        from luna_carreiras.inteligencia.coleta import LeitorPublico,extrair_vagas
        html,_,origem=await asyncio.to_thread(LeitorPublico().ler,c['origem'])
        vagas=extrair_vagas(html,origem,{'nome':v['fonte'],'oficial':True,'url':c['origem']})
        if not any(x['url_canonica']==c['origem'] and x['hash_fonte']==c['hash_anuncio'] and x['estado']=='acessivel' and x['metadados'].get('contato_profissional')==c['destinatario'] for x in vagas):raise ValueError('Anúncio ou destinatário não reconfirmado na origem.')
        return material

    async def confirmar(self,pid,dados):
        p=await self.obter(pid)
        # A repetição exata não reenvia nem cria outra autorização.
        validar_confirmacao({**p,'expira_em':datetime.fromisoformat(p['expira_em'])},dados)
        if p['situacao']!='revisao':
            if p['aprovada_em']:return p
            raise ValueError('Revisão encerrada.')
        if p['modo']=='real':await self.conferir_real(p)
        async with self.pool.acquire() as b,b.transaction():
            await b.execute('SELECT pg_advisory_xact_lock(hashtext($1))','luna-proposta-'+p['oportunidade_id'])
            atual=await self.obter(pid,b)
            if atual['situacao']!='revisao':
                if atual['aprovada_em']:return atual
                raise ValueError('Revisão encerrada.')
            if p['modo']=='real' and await self.duplicada(b,p['oportunidade_id'],pid):raise ValueError('Candidatura anterior ou pendente; confira o histórico.')
            l=await b.fetchrow("UPDATE propostas_candidatura SET situacao='aprovada',aprovada_em=now(),atualizada_em=now() WHERE id=$1 RETURNING *",UUID(pid))
            await self.evento(b,pid,'aprovacao_contextual',{'resumo_sha256':p['resumo_sha256'],'modo':p['modo']})
        return serializar(l)

    async def cancelar(self,pid):
        async with self.pool.acquire() as b,b.transaction():
            p=await self.obter(pid,b)
            if p['situacao']=='cancelada':return p
            if p['requisicao_em'] or p['situacao'] not in {'revisao','aprovada'}:raise ValueError('Execução já iniciada; não é possível prometer cancelamento externo. Confira o histórico.')
            l=await b.fetchrow("UPDATE propostas_candidatura SET situacao='cancelada',atualizada_em=now() WHERE id=$1 RETURNING *",UUID(pid))
            await self.evento(b,pid,'cancelada_pelo_usuario',{'externo':False})
        return serializar(l)

    async def recuperar(self,b):
        # Chamado somente com o lock global de executor adquirido: não há outro emissor ativo.
        linhas=await b.fetch("UPDATE propostas_candidatura SET situacao=CASE WHEN requisicao_em IS NOT NULL THEN 'resultado_incerto' ELSE 'falha_antes_envio' END,atualizada_em=now() WHERE situacao='executando' RETURNING id,situacao")
        for l in linhas:await self.evento(b,l['id'],'recuperacao_interrupcao',{'situacao':l['situacao'],'retry_automatico':False})
        await b.execute("UPDATE propostas_candidatura SET situacao='autorizacao_expirada',atualizada_em=now() WHERE situacao='aprovada' AND expira_em<now()")

    async def reservar(self,b):
        async with b.transaction():
            l=await b.fetchrow("SELECT * FROM propostas_candidatura WHERE situacao='aprovada' AND expira_em>now() ORDER BY aprovada_em LIMIT 1 FOR UPDATE SKIP LOCKED")
            if not l:return None
            await b.execute("UPDATE propostas_candidatura SET situacao='executando',iniciada_em=now(),atualizada_em=now() WHERE id=$1",l['id'])
            await self.evento(b,l['id'],'execucao_iniciada',{'modo':l['modo']})
        return serializar(l)

    async def marcar_requisicao(self,b,pid):
        async with b.transaction():
            alterada=await b.fetchval("UPDATE propostas_candidatura SET requisicao_em=now(),atualizada_em=now() WHERE id=$1 AND situacao='executando' RETURNING id",UUID(pid))
            if not alterada:raise ValueError('Execução não reservada.')
            await self.evento(b,pid,'requisicao_iniciada',{'retry_automatico':False})

    async def finalizar(self,b,p,situacao,recibo=None,diagnostico=None):
        async with b.transaction():
            await b.execute('UPDATE propostas_candidatura SET situacao=$2,recibo=$3::jsonb,concluida_em=now(),atualizada_em=now() WHERE id=$1',UUID(p['id']),situacao,codificar(recibo) if recibo else None)
            await self.evento(b,p['id'],situacao,{'comprovante':bool(recibo),'modo':p['modo'],**({'diagnostico':diagnostico} if diagnostico is not None else {})})
            if situacao=='aceita_provedor' and p['modo']=='real':
                cid=uuid5(NAMESPACE_URL,'luna-envio:'+p['id']);agora=datetime.now(timezone.utc)
                await b.execute("INSERT INTO candidaturas(id,vaga_id,situacao,evidencias,criado_em,atualizado_em) VALUES($1,$2,'confirmada',$3,$4,$4) ON CONFLICT(id) DO NOTHING",cid,UUID(p['oportunidade_id']),codificar({'proposta_id':p['id'],'recibo':recibo,'pdf_sha256':p['conteudo']['pdf_sha256']}),agora)
                await b.execute("INSERT INTO documentos_candidatura(id,candidatura_id,tipo,versao,origem,criado_em) VALUES($1,$2,'curriculo',$3,$4,$5) ON CONFLICT(id) DO NOTHING",uuid5(NAMESPACE_URL,'luna-documento:'+p['id']),cid,str(p['conteudo']['versao_curriculo']),'preparacao:'+p['preparacao_id'],agora)
                await b.execute("INSERT INTO processos_seletivos(id,candidatura_id,situacao,etapa,criado_em,atualizado_em) VALUES($1,$2,'aguardando_resposta','candidatura_enviada',$3,$3) ON CONFLICT(id) DO NOTHING",uuid5(NAMESPACE_URL,'luna-processo:'+p['id']),cid,agora)

    async def acompanhar(self,b):
        # Somente candidatos a associação. Mesmo remetente/assunto não comprova thread nem evolução.
        await b.execute("""INSERT INTO respostas_candidatura(proposta_id,mensagem_id,natureza)
          SELECT p.id,m.id,'possivel_resposta' FROM propostas_candidatura p JOIN mensagens m
          ON lower(m.remetente) LIKE '%'||lower(p.conteudo->>'destinatario')||'%'
          AND m.criado_em>=p.requisicao_em
          WHERE p.modo='real' AND p.situacao='aceita_provedor'
          AND length(p.conteudo->>'destinatario')>5
          ON CONFLICT DO NOTHING""")
