"""Integração isolada. Tokens só em memória; nenhuma escrita na configuração existente."""
import ast,importlib.util,json,os,time
from pathlib import Path
from urllib import request,parse,error
from datetime import datetime
from uuid import uuid4

from luna_carreiras.comunicacao.regras import email_valido,NOME_PDF
from luna_carreiras.comunicacao.assinatura_email import utilizavel
from luna_carreiras.comunicacao.diagnostico import na_fase,anotar,codigo_resposta,registrar

class RejeicaoExplicita(Exception):
    def __init__(self,mensagem='Operação recusada pelo provedor.',codigo=None):
        super().__init__(mensagem)
        # Somente o código numérico; nunca guardar corpo, URL ou cabeçalhos da resposta.
        self.codigo=codigo if isinstance(codigo,int) and 400<=codigo<500 else None

class ZohoSupervisionado:
    def __init__(self):
        self.token=None;self.validade=0;self.conta=None;self.escopos=set()
        self.ultima_resposta={}

    @na_fase('credenciais_carregamento')
    def autenticar(self):
        if self.token and self.validade>time.time()+60:return
        caminho=Path(os.environ.get('LUNA_ZOHO_CLIENT_PATH','/home/luna/.config/zoho-mail/zoho_cliente.py'))
        spec=importlib.util.spec_from_file_location('luna_zoho_somente_leitura',caminho)
        modulo=importlib.util.module_from_spec(spec);spec.loader.exec_module(modulo)
        cliente=modulo.carregar(modulo.CLIENTE)
        caminho_tokens=Path(os.environ.get('LUNA_ZOHO_TOKENS_ENVIO_ARQUIVO',str(modulo.TOKENS)))
        tokens=modulo.carregar(caminho_tokens)
        # O código legado contém o identificador de conta, não credenciais em relatórios.
        for no in ast.walk(ast.parse(caminho.read_text(encoding='utf-8'))):
            if isinstance(no,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='conta' for t in no.targets) and isinstance(no.value,ast.Constant):self.conta=str(no.value.value)
        if not self.conta or not self.conta.isdigit():raise ValueError('Conta Zoho não identificada.')
        # Escopo solicitado na configuração não prova escopo concedido pelo provedor.
        self.escopos=set(str(tokens.get('scope') or '').replace(',',' ').split())
        renovado=tokens.get('renovado_em',0)
        if isinstance(renovado,str):
            try:renovado=datetime.fromisoformat(renovado.replace('Z','+00:00')).timestamp()
            except ValueError:renovado=0
        expira=float(renovado or 0)+int(tokens.get('expires_in',3600))
        if tokens.get('access_token') and expira>time.time()+60:
            self.token=tokens['access_token'];self.validade=expira;return
        base=str(cliente.get('accounts_url','https://accounts.zoho.com')).rstrip('/')
        if base not in {'https://accounts.zoho.com','https://accounts.zoho.eu','https://accounts.zoho.com.au','https://accounts.zoho.in'}:raise ValueError('Servidor OAuth não autorizado.')
        corpo=parse.urlencode({'grant_type':'refresh_token','client_id':cliente['client_id'],'client_secret':cliente['client_secret'],'refresh_token':tokens['refresh_token']}).encode()
        req=request.Request(base+'/oauth/v2/token',data=corpo,headers={'Content-Type':'application/x-www-form-urlencoded'},method='POST')
        with na_fase('oauth_renovacao'):
            with request.urlopen(req,timeout=20) as resposta:
                with na_fase('oauth_resposta'):d=json.load(resposta)
        if not isinstance(d,dict) or not d.get('access_token'):
            raise anotar(ValueError('Renovação OAuth pendente.'),'oauth_resposta',codigo_zoho=codigo_resposta(d))
        self.token=d['access_token'];self.validade=time.time()+int(d.get('expires_in',3600))
        if d.get('scope'):self.escopos=set(d['scope'].replace(',',' ').split())

    def requisitar(self,metodo,caminho,corpo=None,tipo='application/json'):
        self.ultima_resposta={}
        self.autenticar()
        if caminho!='/api/accounts' and not caminho.startswith('/api/accounts/'):raise ValueError('Caminho não autorizado.')
        req=request.Request('https://mail.zoho.com'+caminho,data=corpo,method=metodo,headers={'Authorization':'Zoho-oauthtoken '+self.token,'Content-Type':tipo,'Accept':'application/json'})
        # urllib não repete POSTs automaticamente. Não logar requisições ou respostas brutas.
        operacao=('anexo' if '/messages/attachments' in caminho else 'mensagem' if metodo=='POST' and caminho.endswith('/messages')
            else 'conta' if caminho=='/api/accounts' else 'assinatura' if caminho=='/api/accounts/signature' else 'consulta')
        codigo_http=None
        try:
            with na_fase(operacao+'_http'):
                with request.urlopen(req,timeout=25) as resposta:
                    codigo_http=getattr(resposta,'status',None)
                    with na_fase(operacao+'_resposta'):
                        try:d=json.load(resposta)
                        except Exception as erro:
                            anotar(erro,operacao+'_resposta',codigo_http);raise
        except error.HTTPError as erro:
            # Extrair somente códigos conhecidos, com leitura limitada. Nunca guardar a resposta.
            codigo_zoho=None
            if erro.fp is not None:
                try:codigo_zoho=codigo_resposta(json.loads(erro.read(16384)))
                except Exception:pass
            excecao=RejeicaoExplicita('Provedor recusou a operação.',erro.code) if 400<=erro.code<500 and erro.code not in {408,409,425,429} else TimeoutError('Resultado do provedor não confirmado.')
            raise anotar(excecao,operacao+'_http',erro.code,codigo_zoho) from erro
        with na_fase(operacao+'_resposta',codigo_http):
            if not isinstance(d,dict) or not isinstance(d.get('status'),dict):raise ValueError('Estrutura da resposta não reconhecida.')
            codigo=d['status'].get('code',0)
            if type(codigo) is not int:raise ValueError('Código da resposta não reconhecido.')
        self.ultima_resposta={'codigo_http':codigo_http,'codigo_zoho':codigo_resposta(d)}
        if codigo!=200:
            excecao=RejeicaoExplicita('Operação recusada pelo provedor.',codigo) if 400<=codigo<500 and codigo not in {408,409,425,429} else TimeoutError('Sem resultado definitivo do provedor.')
            raise anotar(excecao,operacao+'_resposta',codigo_http,codigo_resposta(d))
        return d.get('data')

    def capacidade(self):
        fase='credenciais_carregamento'
        try:
            self.autenticar()
            fase='conta_consulta'
            contas=self.requisitar('GET','/api/accounts')
            conta=next((c for c in contas if str(c.get('accountId'))==self.conta),None)
            if not conta:raise ValueError('Conta não confirmada.')
            remetente=conta.get('primaryEmailAddress') or conta.get('mailboxAddress')
            if not email_valido(remetente):raise ValueError('Remetente não confirmado.')
            fase='assinatura_consulta';assinaturas=self.requisitar('GET','/api/accounts/signature')
            if isinstance(assinaturas,dict):assinaturas=[assinaturas]
            # Não escolher entre assinaturas; imagens públicas permitidas são preservadas literalmente.
            assinatura=assinaturas[0].get('content','') if len(assinaturas or [])==1 else None
            fase='assinatura_validacao';autorizada=bool({'ZohoMail.messages.CREATE','ZohoMail.messages.ALL'} & self.escopos)
            pronta=autorizada and utilizavel(assinatura)
            return {'envio_permitido':pronta,'remetente':remetente,'assinatura_html':assinatura or '',
                'escopo_envio_confirmado':autorizada,'assinaturas_disponiveis':len(assinaturas or []),
                'motivo':('Integração pronta; cada envio ainda exige aprovação contextual.' if pronta else
                    'Permissão ZohoMail.messages.CREATE não comprovada; necessário consentimento específico.' if not autorizada else
                    'Assinatura do Zoho ausente, ambígua ou com formato que exige validação adicional.')}
        except Exception as erro:
            return {'envio_permitido':False,'motivo':'Não foi possível verificar conta, escopo e assinatura Zoho. Leitura existente preservada.',
                'diagnostico':registrar(erro,fase)}

    @na_fase('anexo_validacao')
    def carregar_anexo(self,pdf,nome=NOME_PDF):
        if not isinstance(nome,str) or len(nome)>120 or not nome.endswith('.pdf') or any(c in nome for c in ('/','\\','"')) or any(ord(c)<32 or ord(c)==127 for c in nome):raise ValueError('Nome de anexo inválido.')
        pdf=bytes(pdf)
        limite='luna-'+uuid4().hex
        while limite.encode() in pdf:limite='luna-'+uuid4().hex
        # Contrato multipart do Zoho: campo attach e bytes literais do PDF.
        # O envelope não altera o material aprovado; não há fallback após recusa.
        corpo=(f'--{limite}\r\nContent-Disposition: form-data; name="attach"; filename="{nome}"\r\n'
            'Content-Type: application/pdf\r\n\r\n').encode('utf-8')+pdf+f'\r\n--{limite}--\r\n'.encode()
        caminho='/api/accounts/'+self.conta+'/messages/attachments?'+parse.urlencode({'uploadType':'multipart','isInline':'false'})
        dados=self.requisitar('POST',caminho,corpo,'multipart/form-data; boundary='+limite)
        if isinstance(dados,dict):dados=[dados]
        with na_fase('anexo_validacao',**self.ultima_resposta):
            if not isinstance(dados,list) or len(dados)!=1 or not isinstance(dados[0],dict):raise ValueError('Anexo não confirmado.')
            if not all(isinstance(dados[0].get(k),str) and dados[0][k] for k in ('storeName','attachmentName','attachmentPath')):raise ValueError('Campos do anexo não confirmados.')
            return {k:dados[0][k] for k in ('storeName','attachmentName','attachmentPath')}

    @na_fase('mensagem_preparacao')
    def enviar(self,conteudo,anexo):
        from html import escape
        html='<p>'+escape(conteudo['corpo']).replace('\n','<br>')+'</p>'+conteudo['assinatura_html']
        corpo={'fromAddress':conteudo['remetente'],'toAddress':conteudo['destinatario'],'subject':conteudo['assunto'],
            'content':html,'mailFormat':'html','askReceipt':'no','encoding':'UTF-8','attachments':[anexo]}
        dados=self.requisitar('POST','/api/accounts/'+self.conta+'/messages',json.dumps(corpo).encode())
        if not isinstance(dados,dict) or not dados.get('messageId'):raise anotar(TimeoutError('Sem identificador de aceite.'),'mensagem_validacao',**self.ultima_resposta)
        return str(dados['messageId'])

    def conferir_comprovante(self,identificador,conteudo):
        """Somente GET: comprova campos e bytes do anexo sem alterar a mensagem."""
        from email import policy,message_from_string
        from email.utils import getaddresses
        from hashlib import sha256
        if not str(identificador).isdigit():raise ValueError('Identificador de mensagem inválido.')
        dados=self.requisitar('GET','/api/accounts/'+self.conta+'/messages/'+str(identificador)+'/originalmessage')
        bruto=dados.get('content','')
        if not isinstance(bruto,str) or not bruto or len(bruto)>3_000_000:raise ValueError('MIME indisponível para conferência.')
        mensagem=message_from_string(bruto,policy=policy.default)
        nomes=lambda campo:{endereco.lower() for _,endereco in getaddresses(mensagem.get_all(campo,[]))}
        parte=mensagem.get_body(preferencelist=('plain','html')) if mensagem.is_multipart() else mensagem
        texto=parte.get_content() if parte else ''
        if parte and parte.get_content_subtype()=='html':
            from bs4 import BeautifulSoup
            texto=BeautifulSoup(texto,'html.parser').get_text(' ',strip=True)
        anexos=[{'nome':p.get_filename(),'sha256':sha256(p.get_payload(decode=True) or b'').hexdigest()} for p in mensagem.iter_attachments()]
        verificacoes={'remetente':nomes('From')=={conteudo['remetente'].lower()},
            'destinatario':nomes('To')=={conteudo['destinatario'].lower()},
            'assunto':str(mensagem.get('Subject',''))==conteudo['assunto'],
            'corpo_acentuado':' '.join(conteudo['corpo'].split()) in ' '.join(str(texto).split()) and '\ufffd' not in str(texto),
            'anexo_exato':len(anexos)==1 and anexos[0]['nome']==conteudo['arquivo'] and anexos[0]['sha256']==conteudo['pdf_sha256']}
        return {'consulta_somente_leitura':True,'identificador':str(identificador),
            'mime_message_id':str(mensagem.get('Message-ID','')),'verificacoes':verificacoes,
            'todos_confirmados':all(verificacoes.values()),'entrega_ou_leitura_destinatario_comprovada':False}
