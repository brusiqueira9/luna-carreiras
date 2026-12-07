"""Publicação é diferente de coleta, atualização e primeira observação."""
from datetime import date,datetime,timedelta,timezone
from zoneinfo import ZoneInfo

FUSO=ZoneInfo('America/Sao_Paulo')

def proxima_janela(agora):
    local=agora.astimezone(FUSO)
    if 14<=local.hour<23:return agora
    proxima=local.replace(hour=14,minute=0,second=0,microsecond=0)
    if local.hour>=23:proxima+=timedelta(days=1)
    return proxima.astimezone(timezone.utc)

def publicacao(valor,agora=None):
    agora=agora or datetime.now(timezone.utc)
    if not agora.tzinfo:raise ValueError('Relógio de referência sem fuso.')
    original=valor.isoformat() if isinstance(valor,(date,datetime)) else valor
    if not isinstance(original,str) or not original.strip():
        return {'original':original,'precisao':'desconhecida','situacao':'a_confirmar','em_7_dias':False,'instante':None,'dia':None}
    original=original.strip()
    try:
        instante=datetime.fromisoformat(original.replace('Z','+00:00'))
    except ValueError:
        return {'original':original,'precisao':'desconhecida','situacao':'a_confirmar','em_7_dias':False,'instante':None,'dia':None}
    if instante.tzinfo:
        situacao='futura' if instante>agora else 'recente' if instante>=agora-timedelta(days=7) else 'anterior'
        return {'original':original,'precisao':'instante','situacao':situacao,'em_7_dias':situacao=='recente','instante':instante,'dia':instante.astimezone(FUSO).date().isoformat()}
    dia=instante.date();hoje=agora.astimezone(FUSO).date()
    situacao='futura' if dia>hoje else 'recente' if dia>=hoje-timedelta(days=6) else 'anterior'
    return {'original':original,'precisao':'dia' if len(original)==10 else 'hora_sem_fuso',
        'situacao':situacao,'em_7_dias':situacao=='recente','instante':None,'dia':dia.isoformat()}

def recencia(vaga,agora=None):
    meta=vaga.get('metadados') or {}
    resultado=publicacao(meta.get('publicacao_original',vaga.get('publicada_em')),agora)
    if meta.get('natureza_publicacao')=='no_agregador':
        resultado.update(situacao='publicacao_original_a_confirmar',em_7_dias=False)
    return resultado
