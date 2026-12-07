"""Diagnóstico por metadados: jamais serializa mensagem, argumentos ou resposta bruta."""
from contextlib import contextmanager
import json,logging,re
from urllib.error import HTTPError

FASES=frozenset(('desconhecida','credenciais_carregamento','oauth_renovacao','oauth_resposta',
    'conta_consulta','conta_http','conta_resposta','assinatura_consulta','assinatura_http','assinatura_resposta','assinatura_validacao','capacidade_validacao',
    'aprovacao_validacao','pdf_geracao','pdf_validacao','material_validacao','integridade_validacao',
    'duplicacao_validacao','anexo_upload','anexo_http','anexo_resposta','anexo_validacao',
    'mensagem_preparacao','mensagem_http','mensagem_resposta','mensagem_validacao',
    'consulta_http','consulta_resposta','marco_persistencia','resultado_persistencia','ciclo_comunicacao'))
CODIGOS_TEXTUAIS=frozenset(('INVALID_OAUTHSCOPE','INVALID_TICKET','INVALID_TOKEN','INVALID_METHOD',
    'URL_RULE_NOT_CONFIGURED','INVALID_DATA','INVALID_REQUEST','EXTRA_KEY_FOUND_IN_JSON',
    'invalid_grant','invalid_client','invalid_code','access_denied'))

def codigo_seguro(valor,http=False):
    if type(valor) is int and (100<=valor<=599 if http else 0<=valor<=999999):return valor
    if not http and isinstance(valor,str) and valor in CODIGOS_TEXTUAIS:return valor
    return None

def codigo_resposta(dados):
    if not isinstance(dados,dict):return None
    data=dados.get('data');status=dados.get('status')
    candidatos=[data.get('errorCode') if isinstance(data,dict) else None,
        dados.get('error'),status.get('code') if isinstance(status,dict) else None]
    return next((c for v in candidatos if (c:=codigo_seguro(v)) is not None),None)

def anotar(erro,fase,codigo_http=None,codigo_zoho=None):
    anterior=getattr(erro,'_contexto_luna',{})
    if not isinstance(anterior,dict):anterior={}
    contexto={'fase':anterior.get('fase') if anterior.get('fase') in FASES else fase if fase in FASES else 'desconhecida',
        'codigo_http':codigo_seguro(codigo_http,True) or codigo_seguro(anterior.get('codigo_http'),True),
        'codigo_zoho':codigo_seguro(codigo_zoho) if codigo_zoho is not None else codigo_seguro(anterior.get('codigo_zoho'))}
    erro._contexto_luna=contexto
    return erro

@contextmanager
def na_fase(fase,codigo_http=None,codigo_zoho=None):
    try:yield
    except Exception as erro:
        anotar(erro,fase,codigo_http,codigo_zoho)
        raise

class FalhaCapacidade(Exception):
    def __init__(self,diagnostico):
        super().__init__('Capacidade de comunicação não validada.')
        # Mesmo um diagnóstico já estruturado só atravessa a fronteira por esta lista.
        def restringir(no):
            no=no if isinstance(no,dict) else {}
            nome=no.get('classe')
            return {'classe':nome if isinstance(nome,str) and re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,79}',nome) else 'ExcecaoNaoCatalogada',
                'fase':no.get('fase') if no.get('fase') in FASES else 'capacidade_validacao',
                'codigo_http':codigo_seguro(no.get('codigo_http'),True),'codigo_zoho':codigo_seguro(no.get('codigo_zoho')),
                'codigo_sistema':no.get('codigo_sistema') if type(no.get('codigo_sistema')) is int and -4096<=no['codigo_sistema']<=4096 else None}
        raiz=diagnostico if isinstance(diagnostico,dict) else {}
        causas=raiz.get('causas',[])
        self.diagnostico={'versao':1,**restringir(raiz),'causas':[restringir(c) for c in causas[:3]] if isinstance(causas,list) else []}

def diagnosticar(erro,fase):
    if isinstance(erro,FalhaCapacidade):return erro.diagnostico
    cadeia=[];vistos=set();atual=erro
    while isinstance(atual,Exception) and id(atual) not in vistos and len(cadeia)<4:
        vistos.add(id(atual));meta=getattr(atual,'_contexto_luna',{})
        if not isinstance(meta,dict):meta={}
        nome=type(atual).__name__
        cadeia.append({'classe':nome if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,79}',nome) else 'ExcecaoNaoCatalogada',
            'fase':meta.get('fase') if meta.get('fase') in FASES else fase if fase in FASES else 'desconhecida',
            'codigo_http':codigo_seguro(meta.get('codigo_http'),True) or (codigo_seguro(atual.code,True) if isinstance(atual,HTTPError) else None),
            'codigo_zoho':codigo_seguro(meta.get('codigo_zoho')),
            'codigo_sistema':atual.errno if isinstance(atual,OSError) and type(atual.errno) is int and -4096<=atual.errno<=4096 else None})
        atual=atual.__cause__ or (getattr(atual,'reason',None) if isinstance(getattr(atual,'reason',None),Exception) else atual.__context__)
    return {'versao':1,**cadeia[0],'causas':cadeia[1:]}

def exigir_capacidade(capacidade):
    if not capacidade.get('envio_permitido'):
        diagnostico=capacidade.get('diagnostico')
        if diagnostico is None:diagnostico=diagnosticar(ValueError(),'capacidade_validacao')
        raise FalhaCapacidade(diagnostico)

def registrar(erro,fase):
    diagnostico=diagnosticar(erro,fase)
    logging.warning('comunicacao_diagnostico %s',json.dumps(diagnostico,ensure_ascii=False))
    return diagnostico
