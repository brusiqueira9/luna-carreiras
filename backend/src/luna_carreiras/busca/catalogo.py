"""Fontes verificadas; não aceitar endereços arbitrários do navegador."""
from luna_carreiras.inteligencia.fontes import FONTES

CATALOGO=tuple({'id':'regional-'+str(i+1),'tipo':'pagina','intervalo_horas':1,**f} for i,f in enumerate(FONTES))
# Definições antigas apenas para interpretar evidências históricas; não selecionáveis.
CATALOGO_HISTORICO=(
    {'id':'remotive','nome':'Remotive — vagas remotas','tipo':'remotive','url':'https://remotive.com/api/remote-jobs',
     'documentacao':'https://github.com/remotive-com/remote-jobs-api','oficial':False,'intervalo_horas':6,
     'limite':'Dados atrasados 24h; data é a publicação no agregador; não comprova primeira publicação do empregador.'},
    {'id':'jobicy','nome':'Jobicy — vagas remotas para o Brasil','tipo':'jobicy','url':'https://jobicy.com/api/jobs?count=100&geo=brazil',
     'documentacao':'https://jobicy.com/jobs-rss-feed','oficial':False,'intervalo_horas':1,
     'limite':'Feed de sete dias; manter atribuição e link Jobicy. Cobertura limitada a três páginas por execução.'},
)
POR_ID={f['id']:f for f in (*CATALOGO,*CATALOGO_HISTORICO)}
IDS_ATIVOS={f['id'] for f in CATALOGO}

def selecionar(ids):
    if not isinstance(ids,list) or not ids or len(ids)>len(CATALOGO) or any(not isinstance(i,str) or i not in IDS_ATIVOS for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('Escolha fontes do catálogo verificado.')
    return [POR_ID[i] for i in ids]
