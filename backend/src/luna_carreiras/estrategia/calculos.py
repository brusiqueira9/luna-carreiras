"""Cálculos puros sobre fatos explícitos. Nenhuma chamada de rede ou escrita."""
from collections import Counter, defaultdict
from datetime import date, datetime
import json
import re
from zoneinfo import ZoneInfo
from uuid import uuid5, NAMESPACE_URL

from .fontes import normalizar, ler_relatorio, ler_relato_decisao

DESCONHECIDO = 'Não informado'
DIMENSOES = ('fonte', 'canal', 'familia', 'regiao', 'modalidade')
EVENTOS = ('contato_humano', 'entrevista', 'proposta')
ROTULOS = {'contato_humano': 'Contatos humanos', 'entrevista': 'Entrevistas', 'proposta': 'Propostas'}


def objeto(valor):
    if isinstance(valor, dict):
        return valor
    try:
        dado = json.loads(valor)
        return dado if isinstance(dado, dict) else {}
    except (TypeError, ValueError):
        return {}


def texto(valor):
    if not isinstance(valor, str) or normalizar(valor).replace('_', ' ') in ('', '-', '—', 'a confirmar', 'nao informado', 'desconhecido'):
        return DESCONHECIDO
    return valor.strip()[:180]


def dia(valor):
    if isinstance(valor, datetime):
        return valor.astimezone(ZoneInfo('America/Sao_Paulo')).date() if valor.tzinfo else None
    if isinstance(valor, date):
        return valor
    if not isinstance(valor, str):
        return None
    for formato in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(valor.strip(), formato).date()
        except ValueError:
            pass
    return None


def envio_confirmado(valor):
    valor = normalizar(valor)
    if re.search(r'\b(incert[oa]|confirmar|falha|rascunho)\b|\bpendente\b.{0,20}\bconfirmacao\b|\b(?:nao(?: ha| houve)?|sem)\s+(?:envio|enviad[ao]|candidatura)\b', valor):
        return False
    return bool(re.match(r'^(enviad[ao]|concluida)\b', valor) or re.search(r'\benvio comprovado\b', valor))


def fatos_eventos(evidencias, comentario, referencia):
    fatos = {tipo: {'situacao': 'desconhecido', 'data': None, 'origem': None} for tipo in EVENTOS}
    eventos = evidencias.get('eventos_estrategia', [])
    if isinstance(eventos, list):
        for evento in eventos:
            if not isinstance(evento, dict) or evento.get('tipo') not in fatos:
                continue
            if evento.get('situacao') not in ('confirmado', 'nao_ocorreu') or not evento.get('evidencia') or not evento.get('origem'):
                continue
            fato = {'situacao': evento['situacao'], 'data': dia(evento.get('data')), 'origem': str(evento['origem'])[:180], 'natureza': 'Registro estruturado com evidência'}
            anterior = fatos[evento['tipo']]
            if anterior['situacao'] not in ('desconhecido', fato['situacao']):
                fatos[evento['tipo']] = {'situacao': 'conflito', 'data': None, 'origem': None}
            elif anterior['situacao'] != 'conflito':
                fatos[evento['tipo']] = fato
    # Apenas declarações afirmativas explícitas no início do comentário canônico.
    # "triagem RH", "preparação para entrevista" e "etapa" nunca bastam.
    marcadores = {
        'contato_humano': r'^contato humano (?:realizado|efetivado)\b',
        'entrevista': r'^entrevista (?:realizada|concluida)\b',
        'proposta': r'^(?:etapa\s*[-—:]\s*)?proposta recebida\b',
    }
    if referencia:
        for tipo, padrao in marcadores.items():
            if fatos[tipo]['situacao'] == 'desconhecido' and re.match(padrao, normalizar(comentario)):
                fatos[tipo] = {'situacao': 'confirmado', 'data': None, 'origem': referencia, 'natureza': 'Declaração explícita no relatório'}
    return fatos


def preparar_registros(candidaturas, processos, documentos, vinculos, propostas):
    tabelas, referencias, conflitos = {}, {}, set()
    relatos = {}
    for doc in documentos:
        relatos.update(ler_relato_decisao(doc))
        linhas, conflitos_doc, formatos = ler_relatorio(doc['conteudo'])
        tabelas[doc['origem_id']] = (linhas, conflitos_doc)
        referencias[doc['origem_id']] = {
            'tipo': 'Relatório de candidaturas · Cérebro', 'id': doc['origem_id'],
            'versao': str(doc['versao']), 'hash': doc['hash'], 'formatos_linha': formatos,
        }
    origens = defaultdict(list)
    for vinculo in vinculos:
        origens[vinculo['candidatura_id']].append(vinculo['origem_id'])
    por_candidatura = defaultdict(list)
    for processo in processos:
        por_candidatura[processo['candidatura_id']].append(processo)
    propostas = {p['id']: p for p in propostas}
    repetidos = Counter(e['codigo'] for c in candidaturas if isinstance((e := objeto(c.get('evidencias'))).get('codigo'), str))
    registros = []
    for c in candidaturas:
        e = objeto(c.get('evidencias'))
        codigo = e.get('codigo') if isinstance(e.get('codigo'), str) and re.fullmatch(r'[A-Z]{2,6}-\d+', e['codigo']) else None
        classificacao, motivo = 'nao_classificado', 'A origem e a comprovação deste registro precisam de revisão.'
        linha, referencia = {}, None
        for origem in origens[c['id']]:
            tabela, conflitantes = tabelas.get(origem, ({}, set()))
            if codigo in conflitantes:
                conflitos.add(codigo)
            if codigo in tabela:
                linha = tabela[codigo]
                referencia = referencias[origem]
        proposta = propostas.get(e.get('proposta_id'))
        if proposta and c['id'] != str(uuid5(NAMESPACE_URL, 'luna-envio:' + proposta['id'])):
            proposta = None
        if codigo:
            divergente = linha and any(normalizar(e.get(k)) != normalizar(linha.get(k)) for k in ('envio', 'data', 'comentario'))
            if repetidos[codigo] > 1 or codigo in conflitos or divergente:
                classificacao, motivo = 'conflito', 'Código repetido ou divergente na fonte; não compõe o funil.'
            elif c['situacao'] == 'confirmada' and envio_confirmado(e.get('envio')):
                classificacao, motivo = 'profissional_confirmada', 'Envio explicitamente confirmado no histórico canônico.'
            else:
                classificacao, motivo = 'envio_a_confirmar', 'Registro histórico sem comprovação suficiente de envio.'
        elif e.get('modo') == 'ensaio' or re.search(r'\b(demonstracao|demo|ensaio|e1)\b', normalizar(' '.join(str(c.get(k) or '') for k in ('empresa', 'vaga', 'evidencias')))):
            classificacao, motivo = 'demonstracao', 'Registro de demonstração/ensaio, separado das candidaturas profissionais.'
        elif proposta and proposta['modo'] == 'real' and proposta['situacao'] == 'aceita_provedor' and objeto(proposta['recibo']).get('natureza') == 'aceite_pelo_provedor':
            classificacao, motivo = 'profissional_confirmada', 'Envio profissional com recibo de aceite do provedor.'
            referencia = {'tipo': 'Recibo de envio profissional', 'id': proposta['id'], 'versao': str(proposta['concluida_em']), 'hash': proposta['resumo_sha256'], 'formatos_linha': []}
        fonte_evento = referencia['id'] if referencia else ('candidatura:' + c['id'] if codigo else None)
        processos_c = por_candidatura[c['id']]
        comentario = linha.get('comentario') or e.get('comentario') or ''
        eventos = fatos_eventos(e, comentario, fonte_evento)
        if referencia:
            for fato in eventos.values():
                if fato.get('natureza') == 'Declaração explícita no relatório':
                    origem = 'Relatório de candidaturas · ' + str(codigo)
                    fato.update(origem=origem, referencia={**referencia, 'origem': origem, 'natureza': fato['natureza']})
        estados = {p['situacao'] for p in processos_c}
        if len(estados) > 1:
            desfecho = 'a_confirmar'
        elif 'negativa' in estados:
            desfecho = 'encerramento_administrativo' if 'encerramento administrativo' in normalizar(comentario) else 'negativa'
        elif 'congelada' in estados:
            desfecho = 'congelada'
        elif 'etapa' in estados:
            desfecho = 'em_etapa'
        elif estados & {'aguardando', 'aguardando_resposta'}:
            desfecho = 'aguardando_retorno'
        else:
            desfecho = 'a_confirmar'
        adicional = objeto(e.get('estrategia'))
        metadados = objeto(c.get('metadados'))
        fonte = texto(adicional.get('fonte') or linha.get('fonte') or metadados.get('fonte_descoberta'))
        familia = texto(adicional.get('familia') or linha.get('familia') or metadados.get('familia'))
        proveniencias = {}
        for campo, valor in (('fonte', fonte), ('familia', familia)):
            if valor != DESCONHECIDO and referencia:
                proveniencias[campo] = {**referencia, 'origem': 'Relatório de candidaturas · ' + str(codigo), 'natureza': 'Declaração explícita na fonte'}
        canal = texto(adicional.get('canal') or linha.get('canal') or (proposta['canal'] if proposta else None))
        if normalizar(canal) in ('email', 'e-mail', 'e-mail / zoho', 'email / zoho', 'zoho mail'):
            canal = 'E-mail'
        relato = relatos.get(codigo)
        if relato:
            ref = relato['referencia']
            if fonte == DESCONHECIDO:
                fonte = relato['fonte']
                proveniencias['fonte'] = ref
            elif normalizar(fonte) != normalizar(relato['fonte']):
                fonte = DESCONHECIDO
                proveniencias['fonte'] = {**ref, 'natureza': 'Conflito entre fontes; revisar'}
            if canal == DESCONHECIDO:
                canal = relato['canal']
            for fato in eventos.values():
                if fato['situacao'] == 'desconhecido':
                    fato.update(situacao='confirmado', origem=ref['origem'] + ' · ' + codigo,
                                natureza=ref['natureza'], referencia=ref)
                elif fato['situacao'] == 'nao_ocorreu':
                    fato.update(situacao='conflito', data=None, natureza='Conflito entre fontes; revisar', referencia=ref)
        modalidade = texto(adicional.get('modalidade') or linha.get('modalidade') or c.get('modalidade'))
        modalidade = {'remoto':'Remoto','hibrido':'Híbrido','presencial':'Presencial'}.get(normalizar(modalidade), modalidade)
        data_envio = dia(proposta['concluida_em']) if proposta and classificacao == 'profissional_confirmada' else dia(e.get('data'))
        for fato in eventos.values():
            if fato['data'] and data_envio and fato['data'] < data_envio:
                fato.update(situacao='conflito', data=None)
        registros.append({
            'id': c['id'], 'codigo': codigo or c['id'][:8], 'empresa': c.get('empresa') or 'Empresa não informada',
            'vaga': c.get('vaga') or 'Cargo não informado', 'classificacao': classificacao, 'motivo': motivo,
            'data_envio': data_envio, 'eventos': eventos, 'desfecho': desfecho,
            'fonte': fonte,
            'canal': canal,
            'familia': familia, 'proveniencias': proveniencias,
            'regiao': texto(adicional.get('regiao') or linha.get('local') or c.get('cidade')),
            'modalidade': modalidade,
            'referencia': referencia,
            'hora_envio_conhecida': bool(proposta and proposta.get('concluida_em') and classificacao == 'profissional_confirmada'),
        })
    return registros


def medida(registros, tipo):
    total = len(registros)
    positivos = sum(r['eventos'][tipo]['situacao'] == 'confirmado' for r in registros)
    negativos = sum(r['eventos'][tipo]['situacao'] == 'nao_ocorreu' for r in registros)
    desconhecidos = total - positivos - negativos
    return {'tipo': tipo, 'rotulo': ROTULOS[tipo], 'confirmados': positivos, 'nao_ocorreu': negativos,
            'desconhecidos': desconhecidos, 'denominador': total,
            'percentual': round(100 * positivos / total, 1) if total and not desconhecidos else None,
            'percentual_minimo_observado': round(100 * positivos / total, 1) if total else None}


def resumir(registros):
    return {'enviadas': len(registros), 'etapas': [medida(registros, tipo) for tipo in EVENTOS],
            'desfechos': dict(Counter(r['desfecho'] for r in registros))}


def recomendar(registros):
    conhecidas = sum(r['eventos']['entrevista']['situacao'] in ('confirmado', 'nao_ocorreu') for r in registros)
    recomendacoes = [{
        'titulo': 'Complete a evidência de contato e entrevista',
        'fundamento': f'{conhecidas} de {len(registros)} envios têm resultado de entrevista explicitamente informado.',
        'acao': 'Registre o fato e sua origem no histórico antes de comparar conversão. Silêncio não é negativa.',
    }]
    canais = defaultdict(list)
    for r in registros:
        if r['canal'] != DESCONHECIDO:
            canais[r['canal']].append(r)
    suficientes = [(nome, itens, medida(itens, 'entrevista')) for nome, itens in canais.items() if len(itens) >= 20]
    completos = [(nome, itens, m) for nome, itens, m in suficientes if m['desconhecidos'] == 0]
    for nome, itens, m in completos:
        recomendacoes.append({
            'titulo': f'Revisar a estratégia em {nome}',
            'fundamento': f'{m["confirmados"]} entrevistas em {len(itens)} envios com resultado conhecido nesta coorte.',
            'acao': 'Compare aderência, região e acesso humano antes de decidir a prioridade; essa associação não comprova causalidade.',
        })
    if not completos:
        recomendacoes.append({'titulo': 'Ainda não classificar o melhor canal', 'fundamento': 'Faltam grupos com ao menos 20 envios e resultados de entrevista completos.', 'acao': 'Mantenha a prioridade regional e de acesso humano da DEC-019. Nenhum canal foi reordenado.'})
    fontes = defaultdict(list)
    for r in registros:
        if r['fonte'] != DESCONHECIDO:
            fontes[r['fonte']].append(r)
    for nome, itens in fontes.items():
        positivas = [r for r in itens if r['eventos']['entrevista']['situacao'] == 'confirmado']
        if positivas:
            recomendacoes.append({'titulo': f'Revisar a fonte {nome}',
                'fundamento': f'{len(positivas)} entrevista(s) comprovada(s) em {len(itens)} envio(s) desta origem; referência(s): ' + ', '.join(r['codigo'] for r in positivas) + '. A cobertura incompleta impede concluir que é a melhor fonte.',
                'acao': 'Trate o caso como hipótese para busca regional com canal anunciado, conforme a DEC-019. Confirme recência e aderência; não generalize o resultado nem altere a rotina automaticamente.'})
    familias = sorted({r['familia'] for r in registros if r['familia'] != DESCONHECIDO})
    recomendacoes.append({'titulo': 'Termos de busca para revisão',
        'fundamento': ('Famílias explicitamente registradas nesta coorte: ' + '; '.join(familias) + '. A classificação histórica foi preservada; não é prova de conversão por palavra-chave.') if familias else 'Sem família profissional explicitamente registrada nesta coorte; o título não foi usado para preencher a lacuna.',
        'acao': 'Use os nomes dessas famílias como hipóteses de termos e confira requisitos e região. Sem vínculo comprovado entre consulta e resultado, ainda não é possível recomendar ajuste de palavras-chave.' if familias else 'Registre a família e os termos realmente usados antes de recomendar ajustes de palavras-chave.'})
    horas = sum(r['hora_envio_conhecida'] for r in registros)
    recomendacoes.append({'titulo': 'Não definir melhores horários com datas incompletas', 'fundamento': f'{horas} de {len(registros)} envios têm horário de envio comprovado; importação não é envio.', 'acao': 'Sem comparação suficiente, preservar a janela de busca atual. A leitura do teste técnico não compõe essa análise.'})
    return recomendacoes


def analisar(registros, filtros=None, ensaios_zoho=0):
    filtros = filtros or {}
    for chave in filtros:
        if chave not in (*DIMENSOES, 'de', 'ate', 'pagina'):
            raise ValueError('Filtro não reconhecido.')
        if len(str(filtros[chave])) > 180:
            raise ValueError('Filtro acima do limite.')
    limites = {}
    for chave in ('de', 'ate'):
        valor = filtros.get(chave)
        if valor and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', valor):
            raise ValueError('Data inválida.')
        limites[chave] = date.fromisoformat(valor) if valor else None
    if limites['de'] and limites['ate'] and limites['de'] > limites['ate']:
        raise ValueError('A data inicial deve ser anterior à final.')
    try:
        pagina = int(filtros.get('pagina', '1'))
    except (TypeError, ValueError):
        raise ValueError('Página inválida.') from None
    if pagina < 1:
        raise ValueError('Página inválida.')
    disponiveis = {d: sorted({r[d] for r in registros}) for d in DIMENSOES}
    recorte = [r for r in registros if all(not filtros.get(d) or r[d] == filtros[d] for d in DIMENSOES)]
    sem_data = sum(r['data_envio'] is None for r in recorte)
    if limites['de'] or limites['ate']:
        recorte = [r for r in recorte if r['data_envio'] and (not limites['de'] or r['data_envio'] >= limites['de']) and (not limites['ate'] or r['data_envio'] <= limites['ate'])]
    elegiveis = [r for r in recorte if r['classificacao'] == 'profissional_confirmada']
    comparacoes = {}
    for dimensao in DIMENSOES:
        grupos = defaultdict(list)
        for r in elegiveis:
            grupos[r[dimensao]].append(r)
        comparacoes[dimensao] = [{'nome': nome, **resumir(itens)} for nome, itens in sorted(grupos.items(), key=lambda par: (-len(par[1]), par[0]))]
    paginas = max(1, (len(recorte) + 11) // 12)
    pagina = min(pagina, paginas)
    return {
        'versao': 1, 'filtros': filtros, 'opcoes': disponiveis, 'funil': resumir(elegiveis),
        'cobertura': {'total_base': len(registros), 'total_recorte': len(recorte), 'elegiveis': len(elegiveis),
            'por_classificacao': dict(Counter(r['classificacao'] for r in recorte)),
            'ensaios_zoho_excluidos': ensaios_zoho, 'sem_data_envio_no_recorte_de_dimensoes': sem_data,
            'sem_data_excluidos_por_periodo': sem_data if limites['de'] or limites['ate'] else 0,
            'campos_desconhecidos': {d: sum(r[d] == DESCONHECIDO for r in elegiveis) for d in DIMENSOES}},
        'comparacoes': comparacoes, 'recomendacoes': recomendar(elegiveis),
        'registros': {'itens': recorte[(pagina - 1) * 12:pagina * 12], 'total': len(recorte), 'pagina': pagina, 'paginas': paginas},
        'politica': 'DEC-019 · sugestões para revisão; nenhuma alteração automática',
        'limites': ['As taxas exatas só aparecem quando o resultado de todos os envios da coorte é conhecido.',
            'Com dados incompletos, a proporção de eventos comprovados é um mínimo observado, não uma taxa final.',
            'Contato, entrevista e proposta são fatos independentes: uma fase não inventa as anteriores.',
            'Fonte de descoberta não é o canal de envio. Família não é inferida pelo cargo ou pela empresa.',
            'O período usa a data comprovada de envio, nunca a data de importação.'],
    }
