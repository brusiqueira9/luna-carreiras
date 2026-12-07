"""Acervo profissional versionado; sessões fixam uma versão sem colinhas específicas."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
from datetime import datetime, timezone

from .sincronizacao import gravar, ler_json, pasta

PASTA = Path(os.getenv('LUNA_ENTREVISTA_FONTES', '/var/lib/luna-entrevista'))


def sanitizar(texto):
    from .acervo import sanitizar as sanitizar_acervo
    return sanitizar_acervo(texto)


def carregar():
    # Nunca recorrer à antiga fontes.json: ela contém a colinha e o recorte da Império.
    dados = ler_json(pasta()/'base.json')
    if not dados or not dados.get('fontes'):
        raise ValueError('A base geral do Cérebro ainda não está disponível.')
    fontes = [dict(f) for f in dados['fontes'] if 'colinha' not in (f.get('id', '')+' '+f.get('nome', '')).casefold()]
    fontes += ler_json(PASTA/'documentos-adicionais.json', [])
    if not fontes or not all(isinstance(f.get('texto'), str) and f['texto'].strip() for f in fontes):
        raise ValueError('Base profissional vazia ou inválida.')
    versao = sha256(json.dumps([(f['id'], f.get('versao')) for f in fontes], sort_keys=True).encode()).hexdigest()[:20]
    return dict(versao=versao, atualizado=dados['atualizado'], fontes=fontes,
        sincronizacao=ler_json(pasta()/'estado.json', {'estado': 'pronto'}))


def resumo(dados):
    fontes = dados['fontes']
    return dict(versao=dados['versao'], atualizado=dados['atualizado'],
        sincronizacao=dados.get('sincronizacao', {'estado': 'pronto'}),
        totais={categoria: sum(f.get('categoria') == categoria for f in fontes)
                for categoria in ('curriculo', 'carreira', 'projeto', 'documento')},
        fontes=[{**{k: v for k, v in f.items() if k != 'texto'}, 'caracteres': len(f['texto'])} for f in fontes])


def atualizar(dados):
    from pypdf import PdfReader
    identificador = dados.get('id')
    adicionais = ler_json(PASTA/'documentos-adicionais.json', [])
    fonte = next((f for f in adicionais if f['id'] == identificador), None) if identificador else None
    if identificador and fonte is None:
        raise ValueError('Atualize fontes do Cérebro na origem; aqui você pode adicionar currículos.')
    bruto = base64.b64decode(dados['pdf'], validate=True)
    if len(bruto) > 6_000_000 or not bruto.startswith(b'%PDF-'):
        raise ValueError('Use um PDF de até 6 MB.')
    leitor = PdfReader(BytesIO(bruto))
    if leitor.is_encrypted or not 1 <= len(leitor.pages) <= 30:
        raise ValueError('Use PDF pesquisável, sem senha, com até 30 páginas.')
    paginas = [p.extract_text() or '' for p in leitor.pages]
    if any(len(p.strip()) < 40 for p in paginas):
        raise ValueError('Há página sem texto. Faça OCR antes de carregar.')
    texto = sanitizar('\n\n'.join(paginas))
    if len(texto) > 80000:
        raise ValueError('Documento excede o limite de contexto.')
    nome = str(dados.get('nome', 'Currículo.pdf')).replace('\\', '/').split('/')[-1][:160]
    if 'colinha' in nome.casefold():
        raise ValueError('A base geral utiliza currículos e fontes profissionais, sem colinhas.')
    versao = sha256(bruto).hexdigest()
    if any(f.get('versao') == versao for f in carregar()['fontes']):
        return resumo(carregar())
    if fonte is None:
        fonte = dict(id='documento-'+versao[:16], categoria='curriculo', editavel=True,
            prioridade=2, atualidade='referencia', natureza='Currículo acrescentado pelo proprietário; fontes canônicas resolvem divergências históricas.')
        adicionais.append(fonte)
    fonte.update(texto=texto, versao=versao, paginas=len(paginas), nome=nome,
                 origem='Documento adicionado no painel privado', atualizado=datetime.now(timezone.utc).isoformat())
    gravar(PASTA/('documentos-'+versao[:20]+'.json'), adicionais, 0o600)
    gravar(PASTA/'documentos-adicionais.json', adicionais, 0o600)
    return resumo(carregar())
