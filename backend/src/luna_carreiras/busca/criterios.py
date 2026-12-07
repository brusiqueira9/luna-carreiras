"""Recorte obrigatório de descoberta; interesse pessoal não dispensa critérios."""
from datetime import datetime, timezone
from luna_carreiras.inteligencia.perfil import normalizar
from .datas import recencia

NOTA_MINIMA = 65
CANAIS_PRIORITARIOS = ('LinkedIn', 'Sólides', 'Indeed', 'Vagas.com.br', 'Facebook', 'Google')
FONTES_SUSPENSAS = ('jobicy', 'remotive')


def pais(valor):
    if isinstance(valor, dict):
        valor = valor.get('name') or valor.get('identifier') or valor.get('@id')
    texto = normalizar(str(valor or '')).strip()
    return 'BR' if texto in ('br', 'bra', 'brasil', 'brazil') else texto


def nacional(vaga):
    meta = vaga.get('metadados') or {}
    if meta.get('fonte_busca_id') in FONTES_SUSPENSAS:
        return False
    locais = meta.get('paises_vaga') or []
    candidatos = meta.get('paises_candidatos') or []
    # LATAM, global e ausência de país não comprovam uma vaga nacional.
    if not isinstance(locais, list) or not isinstance(candidatos, list):
        return False
    if not locais and not candidatos:
        return False
    return all(pais(p) == 'BR' for p in locais + candidatos)


def selecionar_vaga(vaga, agora=None):
    agora = agora or datetime.now(timezone.utc)
    motivos = []
    if not nacional(vaga):
        motivos.append('Vaga nacional não confirmada ou fonte internacional suspensa.')
    if not recencia(vaga, agora)['em_7_dias']:
        motivos.append('Publicação original fora dos últimos sete dias ou não comprovada.')
    detalhes = vaga.get('detalhes') or {}
    nota = detalhes.get('minimo')
    if isinstance(nota, bool) or not isinstance(nota, (int, float)) or not nota >= NOTA_MINIMA:
        motivos.append('Aderência conservadora abaixo de 65/100 ou não avaliada.')
    if detalhes.get('impedimentos'):
        motivos.append('Há impedimentos identificados na avaliação.')
    validade = vaga.get('valida_ate')
    if isinstance(validade, str):
        try:
            validade = datetime.fromisoformat(validade.replace('Z', '+00:00'))
        except ValueError:
            motivos.append('Validade informada não pôde ser confirmada.')
            validade = None
    if vaga.get('estado') != 'acessivel' or validade and (not validade.tzinfo or validade < agora):
        motivos.append('Anúncio encerrado ou indisponível.')
    return {'elegivel': not motivos, 'nacional_confirmada': nacional(vaga),
            'nota_minima': NOTA_MINIMA, 'motivos': motivos}
