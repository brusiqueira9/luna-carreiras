"""Atualiza o acervo no executor Drive existente, sem compartilhar credenciais com a API."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import time


def gravar(caminho, dados, modo=0o640):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(prefix='.atualizacao-', dir=caminho.parent)
    try:
        with os.fdopen(descritor, 'w', encoding='utf-8') as arquivo:
            os.fchmod(arquivo.fileno(), modo)
            json.dump(dados, arquivo, ensure_ascii=False)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, caminho)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)


def ler_json(caminho, padrao=None):
    try:
        return json.loads(Path(caminho).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return padrao


def pasta():
    return Path(os.getenv('LUNA_ENTREVISTA_BASE', '/var/lib/luna-entrevista/conhecimento'))


def solicitar():
    destino = pasta()
    gravar(destino/'estado.json', {'estado': 'atualizando',
        'mensagem': 'Atualizando currículos e conhecimento profissional do Cérebro.'}, 0o660)
    gravar(destino/'solicitacao.json', {'em': time.time()}, 0o660)
    return {'estado': 'atualizando'}


def sincronizar():
    from .acervo import CANONICAS, classificar, montar_base, normalizar
    from luna_carreiras.adaptadores.cerebro import cliente_cerebro_do_ambiente
    destino = pasta()
    cliente = cliente_cerebro_do_ambiente()
    gravar(destino/'estado.json', {'estado': 'atualizando', 'mensagem': 'Consultando o Cérebro.'})
    # O ID de pasta e a credencial readonly são os já usados pelo executor de leitura.
    registros = json.loads(cliente._executar('lsjson', '--recursive', '--hash', '--files-only',
        '--include', '*.pdf', '--include', '*.PDF', '--include', '*.docx', '--include', '*.md',
        f'{cliente.remoto}:', texto=True))
    anterior = ler_json(destino/'base.json')
    cache = destino/'cache'
    cache.mkdir(exist_ok=True, mode=0o700)
    indice = ler_json(cache/'indice.json', {})
    por_caminho = {r['Path']: r for r in registros}
    novo_indice = {}

    def ler(caminho):
        cliente._validar_caminho(caminho)
        registro = por_caminho[caminho]
        if int(registro.get('Size', 0)) > 8_000_000:
            raise ValueError('Documento excede o limite.')
        assinatura = registro.get('Hashes') or {'modificado': registro.get('ModTime'), 'tamanho': registro.get('Size')}
        chave = sha256(caminho.encode()).hexdigest()
        arquivo = cache/chave
        if (novo_indice.get(caminho) or indice.get(caminho)) == assinatura and arquivo.is_file():
            bruto = arquivo.read_bytes()
        else:
            bruto = cliente._executar('cat', f'{cliente.remoto}:{caminho}')
            if len(bruto) > 8_000_000:
                raise ValueError('Documento excede o limite.')
            descritor = os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descritor, 'wb') as saida:
                saida.write(bruto)
        novo_indice[caminho] = assinatura
        return bruto

    # Quatro leituras pequenas em paralelo; nenhum trabalho de rede ocorre durante respostas.
    elegiveis = [r['Path'] for r in registros if not r.get('IsDir') and classificar(r['Path'])[0]]
    with ThreadPoolExecutor(max_workers=4) as trabalhadores:
        for _ in trabalhadores.map(ler, elegiveis):
            pass
    dados = montar_base(registros, ler, anterior)
    if not dados['fontes'] or not any(f.get('categoria') == 'curriculo' for f in dados['fontes']):
        raise ValueError('Nenhum currículo pôde ser confirmado no Cérebro.')
    presentes = {normalizar(caminho) for f in dados['fontes'] for caminho in f.get('origens', [])}
    if not {normalizar(caminho) for caminho in CANONICAS} <= presentes:
        raise ValueError('Referências profissionais incompletas; a base anterior foi preservada.')
    if dados.get('sincronizacao', {}).get('falhas'):
        raise ValueError('Há documentos indisponíveis; a base anterior foi preservada.')
    gravar(destino/'base.json', dados)
    gravar(cache/'indice.json', novo_indice, 0o600)
    gravar(destino/'estado.json', {'estado': 'pronto', 'mensagem': 'Conhecimento atualizado.',
        'atualizado': datetime.now(timezone.utc).isoformat(),
        'documentos': len(dados['fontes']), 'falhas': dados.get('sincronizacao', {}).get('falhas', [])})
    return dados


async def acompanhar():
    """Um único trabalho no executor; nunca no caminho de geração das respostas."""
    destino = pasta()
    ultima = 0.0
    ultimo_pedido = 0.0
    while True:
        pedido = ler_json(destino/'solicitacao.json', {}).get('em', 0)
        if pedido > ultimo_pedido or time.time()-ultima >= 1800:
            # Uma nova solicitação recebida durante a consulta não pode desaparecer.
            ultimo_pedido = pedido
            try:
                await asyncio.to_thread(sincronizar)
            except Exception as erro:
                # Não persistir mensagem de subprocesso, documento ou credencial.
                gravar(destino/'estado.json', {'estado': 'erro',
                    'mensagem': 'Não foi possível atualizar o Cérebro. A última base permanece disponível.',
                    'tipo': type(erro).__name__, 'atualizado': datetime.now(timezone.utc).isoformat()})
            ultima = time.time()
        await asyncio.sleep(5)
