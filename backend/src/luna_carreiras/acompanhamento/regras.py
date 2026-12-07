"""Regras puras. Não consulta correio, não altera originais nem envia mensagens."""
from .erros import ErroAcompanhamento
from datetime import date,datetime
from zoneinfo import ZoneInfo
from email.utils import parseaddr
import html
import json
import re
import unicodedata

TIPOS = {
    'cadastro','anotacao','aguardando_retorno','resposta_recebida','negativa','etapa',
    'contato_humano','entrevista_realizada','proposta','contratacao','desistencia',
    'congelada','encerramento_administrativo','feedback','envio_confirmado',
    'entrevista_agendada','entrevista_reagendada','entrevista_cancelada',
}
DESFECHOS = {'aguardando_retorno':'aguardando_retorno','negativa':'negativa','etapa':'em_etapa',
    'resposta_recebida':'em_etapa','entrevista_realizada':'em_etapa','proposta':'em_etapa',
    'contratacao':'contratada','desistencia':'desistencia','congelada':'congelada',
    'encerramento_administrativo':'encerramento_administrativo'}
ESTADOS = {'aguardando_retorno':'aguardando','em_etapa':'etapa','negativa':'negativa',
    'contratada':'contratada','desistencia':'desistencia','congelada':'congelada',
    'encerramento_administrativo':'encerrada'}
FATOS = {'contato_humano':'contato_humano','entrevista_realizada':'entrevista','proposta':'proposta'}
TERMINAIS = {'negativa','contratada','desistencia','encerramento_administrativo'}

def objeto(valor):
    if isinstance(valor,dict):
        return valor
    try:
        valor=json.loads(valor)
        return valor if isinstance(valor,dict) else {}
    except (ValueError,TypeError):
        return {}

def normalizar(valor):
    return ''.join(c for c in unicodedata.normalize('NFD',str(valor or '')) if unicodedata.category(c)!='Mn').casefold()

def texto(valor, limite=2000, obrigatorio=False):
    if not isinstance(valor,str):
        raise ErroAcompanhamento('Informe um texto válido.')
    valor=valor.strip()
    if len(valor)>limite or obrigatorio and not valor:
        raise ErroAcompanhamento('Confira o preenchimento e o tamanho do texto.')
    return valor

ORIGENS_CANDIDATURA = {
    'linkedin': ('LinkedIn', 'LI'),
    'indeed': ('Indeed', 'IN'),
    'google': ('Google', 'GO'),
    'gupy': ('Gupy', 'GU'),
    'solides': ('Sólides', 'SO'),
    'vagas.com.br': ('Vagas.com.br', 'VA'),
    'facebook': ('Facebook', 'FB'),
    'email': ('E-mail', 'EM'),
    'e-mail': ('E-mail', 'EM'),
    'outro': ('Outro', 'OT'),
}

def origem_candidatura(valor):
    origem=normalizar(texto(valor,80,True))
    try:
        return ORIGENS_CANDIDATURA[origem]
    except KeyError as erro:
        raise ErroAcompanhamento('Escolha uma origem de candidatura válida.') from erro

def proximo_codigo(prefixo, codigos):
    padrao=re.compile(r'^'+re.escape(prefixo)+r'-(\d+)$')
    maior=max((int(m.group(1)) for codigo in codigos if (m:=padrao.fullmatch(str(codigo or '')))),default=0)
    return f'{prefixo}-{maior+1:02d}'

def campos_proxima_acao(pedido, passo):
    responsavel = pedido.get('responsavel_acao', '')
    prazo = pedido.get('prazo_acao', '')
    if responsavel not in ('', 'titular', 'empresa'):
        raise ErroAcompanhamento('Selecione um responsável válido.')
    if prazo:
        if not isinstance(prazo, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', prazo):
            raise ErroAcompanhamento('Informe um prazo válido.')
        try:
            date.fromisoformat(prazo)
        except ValueError as erro:
            raise ErroAcompanhamento('Informe um prazo válido.') from erro
    if (prazo or responsavel) and not passo:
        raise ErroAcompanhamento('Descreva o próximo passo para vincular responsável ou prazo.')
    return {'responsavel_acao': responsavel, 'prazo_acao': prazo}


def data_fato(valor):
    if valor in (None,''):
        return None
    if not isinstance(valor,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',valor):
        raise ErroAcompanhamento('Informe uma data válida.')
    d=date.fromisoformat(valor)
    if d>datetime.now(ZoneInfo('America/Sao_Paulo')).date():
        raise ErroAcompanhamento('A data de um fato realizado não pode ser futura.')
    return d

def negativa_explicita(assunto, conteudo):
    # Não interpretar trecho citado de mensagem anterior como resposta atual.
    texto_limpo=re.split(r'<blockquote\b|(?:^|\n)(?:Em .+ escreveu:|On .+ wrote:|De:|From:)',str(conteudo or ''),maxsplit=1,flags=re.I)[0]
    t=normalizar(html.unescape(re.sub(r'<[^>]*>',' ',texto_limpo)))
    if re.search(r'\b(?:gostariamos de agendar|convidamos voce|voce avancou|selecionado para a proxima etapa)\b',t):
        return False
    if any(p in normalizar(assunto) for p in ('newsletter','vagas recomendadas','alerta de vagas')):
        return False
    padroes=(r'\bnao foi selecionad[oa]\b',r'\bnao (?:seguiremos|prosseguiremos|avancaremos) com (?:a )?(?:sua candidatura|seu perfil)\b',
        r'\bdecidimos (?:seguir|prosseguir|avancar) com outr[oa]s? candidat',
        r'\bnao daremos continuidade (?:a|ao) (?:sua candidatura|seu processo)',
        r'\bnot (?:been )?selected\b',r'\bnot moving forward with your application\b')
    return any(re.search(p,t) for p in padroes)

def correspondencias(mensagem, referencias):
    remetente=parseaddr(mensagem['remetente'])[1].casefold()
    t=normalizar(mensagem['assunto']+' '+str(mensagem.get('conteudo') or ''))
    encontrados=set()
    for ref in referencias:
        protocolo=normalizar(ref['protocolo'])
        if remetente==ref['remetente'].casefold() and re.search(r'\b(?:protocolo|candidatura|application|requisicao|vaga|job)\s*(?:n[ºo.]?|id|#|:|-)*\s*'+re.escape(protocolo)+r'(?![\w-])',t):
            encontrados.add(str(ref['candidatura_id']))
    return encontrados

def ativos(eventos):
    anulados={str(e['compensacao_de']) for e in eventos if e.get('compensacao_de')}
    return [e for e in eventos if not e.get('compensacao_de') and str(e['id']) not in anulados]

def projetar(registro, eventos):
    r={**registro,'eventos':{k:dict(v) for k,v in registro.get('eventos',{}).items()}}
    dia_estado=None
    for e in ativos(eventos):
        tipo=e['tipo']
        criado=e.get('criado_em')
        dia_evento=e.get('data_fato') or (criado.astimezone(ZoneInfo('America/Sao_Paulo')).date() if criado else None)
        atual=not dia_estado or not dia_evento or dia_evento>=dia_estado
        if tipo in DESFECHOS and atual:
            r['desfecho']=DESFECHOS[tipo]
            dia_estado=dia_evento
        elif tipo in ('entrevista_agendada','entrevista_reagendada') and atual and r.get('desfecho') not in TERMINAIS:
            r['desfecho']='em_etapa'
        if tipo in FATOS:
            r['eventos'][FATOS[tipo]]={'situacao':'confirmado','data':e['data_fato'],
                'origem':'Registro operacional · '+str(e['id']),
                'natureza':'E-mail associado' if e['origem']=='email' else 'Declaração do titular'}
        if tipo=='envio_confirmado':
            r.update(classificacao='profissional_confirmada',motivo='Envio declarado com evidência pelo titular.',
                data_envio=e['data_fato'],referencia={'tipo':'Registro operacional','id':str(e['id']),
                'versao':str(e['sequencia']),'hash':e['resumo_sha256'],'formatos_linha':[]})
        if tipo=='correcao' and objeto(e.get('dados')).get('escopo')=='cadastro_manual':
            r['data_envio']=e.get('data_fato')
    return r


def projetar_compromissos(compromissos, eventos):
    realizados={objeto(e.get('dados')).get('compromisso_id'):e for e in ativos(eventos) if e['tipo']=='entrevista_realizada'}
    resultado=[]
    for compromisso in compromissos:
        item=dict(compromisso);evento=realizados.get(str(item['id']))
        if evento and item['situacao']!='cancelado':
            item.update(situacao='realizado',realizada_em=evento.get('data_fato'),evento_realizacao_id=str(evento['id']))
        resultado.append(item)
    return resultado


def validar_entrevista_realizada(compromissos,eventos,identificador):
    elegiveis=[a for a in projetar_compromissos(compromissos,eventos) if a['situacao'] not in ('cancelado','realizado') and objeto(a.get('detalhes_entrevista')).get('tipo_compromisso','entrevista')=='entrevista']
    if identificador and not any(str(a['id'])==identificador for a in elegiveis):
        raise ErroAcompanhamento('Escolha uma entrevista pendente desta candidatura.')
    if not identificador and elegiveis:
        raise ErroAcompanhamento('Selecione a entrevista realizada para atualizar seu agendamento.')
    return identificador or None
