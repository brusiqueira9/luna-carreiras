"""Adaptador do relatório canônico. Não altera seu conteúdo nem o importador."""
import re
from html.parser import HTMLParser
import unicodedata


def normalizar(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', str(texto or ''))
                   if unicodedata.category(c) != 'Mn').casefold().strip()


def declaracao(texto, padrao):
    """Aceita apenas um valor declarado, nunca classifica pelo título/empresa."""
    valores = {m.strip() for m in re.findall(padrao, texto, re.I)}
    return next(iter(valores)) if len(valores) == 1 else ''


def ler_relato_decisao(documento):
    caminho = documento.get('caminho', '')
    if not normalizar(caminho).endswith('dec-019 - prioridade a contratacao verificavel e canais diretos.md'):
        return {}
    conteudo = documento['conteudo']
    if 'A sequência é confirmada pelo relato de Usuário, sem alegar observação independente.' not in conteudo:
        return {}
    # Contrato explícito desta nota canônica. Sem associação por nome de empresa.
    padrao = (r'Informou que a única oportunidade com contato RH → entrevista → conversa com gestores → proposta foi '
              r'\*\*[^*\n]+ — ([A-Z]{2,6}-\d+)\*\*, descoberta em grupo regional do Facebook e enviada diretamente por e-mail\.')
    codigos = re.findall(padrao, conteudo)
    if len(codigos) != 1:
        return {}
    return {codigos[0]: {'fonte': 'Grupo regional do Facebook', 'canal': 'E-mail',
            'referencia': {'id': documento['origem_id'], 'versao': str(documento['versao']),
                'hash': documento['hash'], 'origem': caminho, 'natureza': 'Relato do titular'}}}


class LeitorTabela(HTMLParser):
    def __init__(self):
        super().__init__()
        self.linhas = []
        self.celula = None
        self.celulas = []
        self.atributos = {}
        self.principais = []
        self.principal = ''
        self.profundidade_nota = 0

    def handle_starttag(self, tag, atributos):
        if tag == 'tr':
            self.celulas = []
            self.principais = []
            self.atributos = dict(atributos)
        if tag == 'td':
            self.celula = ''
            self.principal = ''
            self.profundidade_nota = 0
        if tag == 'small':
            self.profundidade_nota += 1
            if self.celula is not None:
                self.celula += '\n'
        if tag == 'br' and self.celula is not None:
            self.celula += '\n'

    def handle_data(self, texto):
        if self.celula is not None:
            self.celula += texto
            if not self.profundidade_nota:
                self.principal += texto

    def handle_endtag(self, tag):
        if tag == 'small':
            self.profundidade_nota = max(0, self.profundidade_nota - 1)
        if tag == 'td' and self.celula is not None:
            self.celulas.append(self.celula.strip())
            self.principais.append(' '.join(self.principal.split()))
            self.celula = None
        if tag == 'tr' and self.celulas:
            self.linhas.append((self.atributos.copy(), self.celulas[:], self.principais[:]))


def ler_relatorio(conteudo):
    leitor = LeitorTabela()
    leitor.feed(conteudo)
    registros, conflitos = {}, set()
    formatos = set()
    for atributos, celulas, principais in leitor.linhas:
        if len(celulas) not in (17, 21):
            continue
        codigo = re.match(r'^([A-Z]{2,6}-\d+)\b', celulas[0])
        if not codigo:
            continue
        # O arquivo atual conserva linhas de 17 campos sob cabeçalhos ampliados.
        # O contrato vem do formato da linha, jamais do cabeçalho desalinhado.
        deslocamento = 4 if len(celulas) == 21 else 0
        formatos.add(len(celulas))
        linha = {
            'codigo': codigo[1],
            'canal': principais[1 + deslocamento],
            'local': principais[4 + deslocamento],
            'modalidade': atributos.get('data-modalidade') or celulas[5 + deslocamento],
            'envio': celulas[8 + deslocamento],
            'data': atributos.get('data-data', ''),
            'comentario': atributos.get('data-comentario', ''),
            'fonte': atributos.get('data-fonte-descoberta') or declaracao(celulas[1 + deslocamento] + '\n' + celulas[16 + deslocamento], r'\bOrigem:\s*(publicação do LinkedIn)\b').capitalize().replace('linkedin', 'LinkedIn'),
            'familia': atributos.get('data-familia') or declaracao(celulas[7 + deslocamento], r'\bFam[íi]lia\s+(?:[ABC]\s*[-—:]\s*)?([\w/ +–-]{2,100})(?=[.;\n]|$)'),
        }
        if codigo[1] in registros and registros[codigo[1]] != linha:
            conflitos.add(codigo[1])
        registros[codigo[1]] = linha
    for codigo in conflitos:
        registros.pop(codigo, None)
    return registros, conflitos, sorted(formatos)
