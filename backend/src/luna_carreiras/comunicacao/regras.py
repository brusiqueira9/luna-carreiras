"""Políticas puras, sem credenciais ou efeitos externos."""
from datetime import datetime, timezone
from hashlib import sha256
import json,re

NOME_PDF='Curriculo Ana Costa.pdf'
TERMINAIS={'cancelada','bloqueada','interacao_humana','falha_antes_envio','falha_rejeitada','simulada','aceita_provedor','resultado_incerto','autorizacao_expirada'}

def assinatura(conteudo):
    return sha256(json.dumps(conteudo,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()

def email_valido(valor):
    return isinstance(valor,str) and len(valor)<=254 and re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',valor) is not None

def verificar(vaga,material,capacidade,agora=None,justificativa=None):
    agora=agora or datetime.now(timezone.utc);b=[]
    a=vaga.get('detalhes') or {};m=vaga.get('metadados') or {}
    if not vaga.get('empresa') or not vaga.get('titulo') or not m.get('fonte_oficial'):b.append('Empresa e anúncio precisam de fonte oficial verificável.')
    if any('\r' in str(vaga.get(k,'')) or '\n' in str(vaga.get(k,'')) or len(str(vaga.get(k,'')))>160 for k in ('empresa','titulo')):b.append('Nome da empresa ou título inválido para a mensagem.')
    prazo=vaga.get('valida_ate')
    if isinstance(prazo,str):prazo=datetime.fromisoformat(prazo.replace('Z','+00:00'))
    if vaga.get('estado')!='acessivel' or (prazo and prazo<=agora):b.append('Anúncio encerrado ou indisponível.')
    if not prazo:b.append('Prazo da candidatura não confirmado pelo anúncio.')
    if vaga.get('curadoria')!='priorizada':b.append('Registre seu interesse antes de candidatar.')
    if a.get('minimo',0)<50:b.append('DEC-019: score conservador abaixo de 50; candidatura bloqueada.')
    elif a.get('minimo',0)<65:
        j=justificativa or {}
        fontes={str(f.get('origem_id')) for f in material.get('fontes',[])}
        if not isinstance(j,dict) or not isinstance(j.get('motivo'),str) or not 40<=len(j['motivo'].strip())<=1500 or str(j.get('origem_id')) not in fontes:
            b.append('DEC-019: falta justificativa estratégica com referência ao histórico comprovado para a faixa 50–64. A confirmação desta versão será a autorização aplicável.')
    if any(x.get('obrigatorio') and not x.get('atendido') for x in a.get('requisitos',[])):b.append('Há requisito obrigatório sem comprovação no seu histórico.')
    if a.get('impedimentos'):b.append('Resolva os impedimentos da análise antes do envio.')
    if material.get('situacao')!='revisada_pelo_usuario':b.append('Conclua a revisão humana do currículo selecionado.')
    pdf=material.get('pdf')
    if not pdf or not bytes(pdf).startswith(b'%PDF-'):b.append('Currículo PDF indisponível ou inválido.')
    if not m.get('contato_verificado') or not email_valido(m.get('contato_profissional')):b.append('Destinatário de candidatura não publicado e verificado na origem.')
    if not capacidade.get('envio_permitido'):b.append(capacidade.get('motivo','Permissão de envio Zoho ainda não comprovada.'))
    return list(dict.fromkeys(b))

def validar_confirmacao(proposta,dados,agora=None):
    agora=agora or datetime.now(timezone.utc)
    if dados.get('confirmo') is not True:raise ValueError('Confirme expressamente esta mensagem.')
    if dados.get('resumo_sha256')!=proposta['resumo_sha256'] or dados.get('desafio')!=str(proposta['desafio']):raise ValueError('A revisão mudou. Confira novamente a versão exata.')
    if proposta['expira_em']<=agora:raise ValueError('Revisão expirada. Prepare uma nova revisão.')
    if proposta['bloqueios']:raise ValueError('Resolva os bloqueios antes de confirmar.')

def recibo_publico(provedor_id,simulado=False):
    return {'identificador':str(provedor_id),'natureza':'simulacao' if simulado else 'aceite_pelo_provedor',
            'entrega_ao_destinatario_comprovada':False,'registrado_em':datetime.now(timezone.utc).isoformat()}
