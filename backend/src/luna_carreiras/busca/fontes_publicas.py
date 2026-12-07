"""Adaptadores dos feeds públicos documentados, sem credenciais ou páginas privadas."""
from datetime import datetime,timezone
from hashlib import sha256
from html import unescape
import ipaddress,json,re,socket,time
from urllib import request,parse,error
from bs4 import BeautifulSoup
from .datas import publicacao
from luna_carreiras.inteligencia.coleta import descobrir as descobrir_pagina,pertence_escopo
from luna_carreiras.inteligencia.perfil import normalizar

class FonteIndisponivel(ValueError):pass

class SemRedirecionamento(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def ler_json(url):
    p=parse.urlsplit(url)
    if p.scheme!='https' or p.hostname not in ('remotive.com','jobicy.com') or p.port not in (None,443) or p.username or p.password or p.path not in ('/api/remote-jobs','/api/jobs'):
        raise FonteIndisponivel('Endereço fora do feed documentado.')
    try:
        enderecos=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
        if not enderecos or any(not ipaddress.ip_address(e[4][0]).is_global for e in enderecos):raise FonteIndisponivel('Endereço privado não é fonte.')
        with request.build_opener(SemRedirecionamento()).open(request.Request(url,headers={'User-Agent':'LunaCarreiras/3.0 pesquisa pessoal limitada','Accept':'application/json','Accept-Encoding':'identity'}),timeout=20) as r:
            if r.headers.get_content_type()!='application/json':raise FonteIndisponivel('Formato inesperado no feed.')
            bruto=r.read(5_000_001)
            if len(bruto)>5_000_000:raise FonteIndisponivel('Feed acima do limite de leitura.')
            d=json.loads(bruto)
        if not isinstance(d,dict) or d.get('success') is False or not isinstance(d.get('jobs'),list):raise FonteIndisponivel('Resposta não confirmou uma lista de vagas.')
        return d
    except (OSError,ValueError) as e:
        if isinstance(e,FonteIndisponivel):raise
        raise FonteIndisponivel('Feed indisponível; manter a última coleta válida.') from None

def escopo(vaga):
    titulo=normalizar(vaga['titulo'])
    return pertence_escopo(vaga) or any(t in titulo for t in ('technical support','it support','helpdesk','service desk','systems analyst','infrastructure','software engineer','software developer','backend developer','full stack','fullstack'))

def normalizar_anuncio(bruto,fonte,agora):
    tipo=fonte['tipo'];remotive=tipo=='remotive'
    titulo=str(bruto.get('title' if remotive else 'jobTitle') or '').strip()
    empresa=str(bruto.get('company_name' if remotive else 'companyName') or '').strip()
    descricao=BeautifulSoup(unescape(str(bruto.get('description' if remotive else 'jobDescription') or '')),'html.parser').get_text('\n',strip=True)
    url=str(bruto.get('url') or '')
    p=parse.urlsplit(url);host='remotive.com' if remotive else 'jobicy.com'
    if p.scheme!='https' or p.hostname!=host or p.username or p.password or p.port not in (None,443):raise FonteIndisponivel('Link da vaga não pertence ao publicador.')
    if not titulo or not empresa or not 80<=len(descricao)<=60000:raise FonteIndisponivel('Anúncio incompleto ou acima do limite.')
    data=publicacao(bruto.get('publication_date' if remotive else 'pubDate'),agora)
    local=str(bruto.get('candidate_required_location' if remotive else 'jobGeo') or '').strip()
    # Texto remoto não concede elegibilidade mundial; a restrição original fica visível.
    meta={'fonte_oficial':False,'fonte_descoberta':url,'fonte_oficial_url':None,'publicador':fonte['nome'],
        'id_publicador':str(bruto.get('id') or ''),'fonte_busca_id':fonte['id'],
        'publicacao_original':data['original'],'precisao_publicacao':data['precisao'],
        'publicacao_dia':data['dia'],'natureza_publicacao':'no_agregador' if remotive else 'declarada_pelo_publicador',
        'restricao_geografica':local or 'Não informada pelo publicador','contato_verificado':False,
        'restricao_brasil_confirmada':any(t in normalizar(local) for t in ('brazil','brasil','latam','latin america','worldwide','anywhere','global')),
        'contato_profissional':None,'canal_proprio':False,'atribuicao_url':url,
        'atividade':'Anúncio no feed público; confirmar origem e elegibilidade antes de candidatar.'}
    return {'url_canonica':url,'fonte':fonte['nome'],'empresa':empresa,'titulo':titulo,'descricao':descricao,
        'cidade':local or None,'modalidade':'Remoto','nivel':titulo,'regime':None,
        'salario_minimo':None,'salario_maximo':None,'unidade_salario':None,
        'publicada_em':data['instante'],'valida_ate':None,'verificada_em':agora,'estado':'acessivel',
        'hash_fonte':sha256(json.dumps(bruto,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),'metadados':meta}

def coletar(fonte,leitor=ler_json,agora=None):
    agora=agora or datetime.now(timezone.utc)
    if fonte['tipo']=='pagina':
        vagas,estado=descobrir_pagina(fonte)
        return vagas,{**estado,'completa':estado['situacao']=='lida' and estado.get('falhas',0)==0 and not estado.get('limite_atingido'),
            'limite':'Até dez páginas de anúncios por fonte; não é varredura total do portal.'}
    vagas=[];incompletos=0;paginas=0;vistos=set();url=fonte['url'];mais=False
    while url and paginas<3:
        try:d=leitor(url)
        except FonteIndisponivel:
            if not paginas:raise
            mais=True;break
        paginas+=1
        for bruto in d['jobs']:
            if not isinstance(bruto,dict):incompletos+=1;continue
            try:v=normalizar_anuncio(bruto,fonte,agora)
            except FonteIndisponivel:incompletos+=1;continue
            if v['url_canonica'] not in vistos and escopo(v):
                vagas.append(v);vistos.add(v['url_canonica'])
        cursor=d.get('nextCursor');mais=d.get('hasMore') is True
        if fonte['tipo']!='jobicy' or not mais:break
        if not isinstance(cursor,str) or not cursor or len(cursor)>4000:break
        url=fonte['url']+'&cursor='+parse.quote(cursor,safe='')
        if paginas<3:time.sleep(1)
    return vagas,{'fonte':fonte['nome'],'paginas':paginas,'incompletos':incompletos,'completa':not mais and not incompletos,
        'situacao':'parcial' if mais or incompletos else 'lida','limite':fonte.get('limite',''),'vagas':len(vagas)}
