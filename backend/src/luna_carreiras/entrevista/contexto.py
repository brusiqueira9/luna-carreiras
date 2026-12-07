"""Recuperação local limitada; o acervo completo não é enviado a cada pergunta."""
from collections import Counter
from hashlib import sha256
import math
import re
import unicodedata

_CACHE = {}


def palavras(texto):
    texto = ''.join(c for c in unicodedata.normalize('NFKD', texto.casefold()) if not unicodedata.combining(c))
    ignorar = {'como','voce','para','uma','que','com','por','mais','sua','seu','qual','essa','esse','sobre',
        'conta','conte','falar','fale','das','dos','nos','nas','tem','foi','era','isso','meu','minha','pode','quais'}
    return {p for p in re.findall(r'[a-z0-9]+', texto) if len(p) > 2 and p not in ignorar}


def indexar(fontes):
    chave = fontes.get('versao') or sha256(str(fontes).encode()).hexdigest()
    if chave in _CACHE:
        return _CACHE[chave]
    blocos = []
    for fonte in fontes['fontes']:
        if 'colinha' in (fonte.get('id','')+' '+fonte.get('nome','')).casefold():
            continue
        trechos, trecho = [], ''
        for linha in fonte['texto'].splitlines():
            if len(trecho)+len(linha)>1150 and trecho:
                trechos.append(trecho.strip())
                trecho = ''
            # Linhas longas são divididas sem descartar o final da informação.
            for parte in re.findall(r'.{1,1100}(?:\s|$)|.{1,1100}', linha):
                if len(trecho)+len(parte)>1250 and trecho:
                    trechos.append(trecho.strip())
                    trecho=''
                trecho += parte+'\n'
        if trecho.strip():
            trechos.append(trecho.strip())
        for texto in trechos:
            blocos.append((fonte, texto, palavras(texto), palavras(fonte.get('nome','')+' '+fonte.get('caminho',''))))
    frequencia = Counter(t for _,_,termos,_ in blocos for t in termos)
    if len(_CACHE)>=4:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[chave] = blocos, frequencia
    return _CACHE[chave]


def selecionar(pergunta, fontes, historico=(), contexto=''):
    termos = palavras(pergunta)
    if termos & {'infraestrutura','servidores'}:
        termos |= {'windows','linux','docker','redes','firewall','logs'}
    if termos & {'suporte','experiencia','trajetoria','recente'}:
        termos |= {'EmpresaExemplo','usuarios','siagri','analista','industria','suporte','sistemas'}
    if termos & {'habilidades','competencias','conhecimento'}:
        termos |= {'competencias','profissional','estudo'}
    if termos & {'projetos','projeto'}:
        termos |= {'athonpace','kratos','portfolio'}
    if len(palavras(pergunta))<4 and historico:
        termos |= palavras(historico[-1]['pergunta'])
    blocos, frequencia = indexar(fontes)
    contexto_termos = palavras(contexto)
    candidatos = []
    for fonte, trecho, tokens, titulo in blocos:
        comuns = termos & tokens
        pontos = sum(math.log(1+len(blocos)/(1+frequencia[t])) for t in comuns)
        if not pontos:
            continue
        pontos += min(2, len(contexto_termos & tokens)*.15)
        pontos += sum(1.5 for t in palavras(pergunta) & titulo if t not in {'curriculo','usuario','siqueira','profissional','carreira'})
        pontos *= {0:1.8,1:1.45,2:1.15,3:.75}.get(fonte.get('prioridade',2),1)
        identificador = sha256((fonte['id']+fonte.get('versao','')+trecho).encode()).hexdigest()[:12]
        candidatos.append((pontos, dict(id=identificador, fonte=fonte['id'], nome=fonte.get('nome',''),
            natureza=fonte.get('natureza',''), atualidade=fonte.get('atualidade','referencia'),
            prioridade=fonte.get('prioridade',2), texto=trecho)))
    candidatos.sort(key=lambda x: -x[0])
    selecionados, vistos, por_fonte, tamanho = [], set(), Counter(), 0
    for _, evidencia in candidatos:
        texto = ' '.join(evidencia['texto'].split())
        if texto in vistos or por_fonte[evidencia['fonte']]>=3 or tamanho+len(texto)>10000:
            continue
        selecionados.append(evidencia)
        vistos.add(texto)
        tamanho += len(texto)
        por_fonte[evidencia['fonte']] += 1
        if len(selecionados)>=12:
            break
    return selecionados
