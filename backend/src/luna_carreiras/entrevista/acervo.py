"""Catálogo profissional privado, sem roteiros específicos de entrevistas.

O transporte é injetado: o mesmo índice atende Drive e cofre local, sem abrir
configurações ou conhecer credenciais. Cada extração preserva sua proveniência.
"""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
import unicodedata
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile


MAXIMO_BYTES = 8_000_000
MAXIMO_TEXTO = 180_000


class FalhaDocumento(ValueError):
    """Somente diagnósticos locais fixos, sem conteúdo do documento."""


def normalizar(valor):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(valor).casefold())
                   if not unicodedata.combining(c))


CANONICAS = {
    'Áreas/Carreira/'+nome+'.md': 'carreira' for nome in (
        'Bases de currículo', 'Competências e habilidades profissionais',
        'Experiência profissional na AgroCP', 'Experiência profissional autônoma em TI',
        'Formação acadêmica de Ana Costa', 'Busca por oportunidade profissional',
        'Currículos reutilizáveis')
}
CANONICAS.update({
    'Recursos/Oficiais/Currículo oficial.md': 'carreira',
    'Projetos/AthonPace/AthonPace.md': 'projeto',
    'Projetos/Kratos/Kratos.md': 'projeto',
    'Projetos/Portfólio/2026-10-02/PORTFOLIO_SOURCE_OF_TRUTH.md': 'projeto',
    'Projetos/HomeLab e Jarvis/LEIA-ME.md': 'projeto',
    'Projetos/HomeLab e Jarvis/Arquitetura.md': 'projeto',
    'Projetos/Luna Carreiras/01-VISAO-GERAL.md': 'projeto',
    'Projetos/Luna Carreiras/02-ARQUITETURA.md': 'projeto',
})
_CANONICAS = {normalizar(caminho): categoria for caminho, categoria in CANONICAS.items()}
CURRICULOS_VIGENTES = {
    normalizar('Áreas/Carreira/Revisões de identidade/2026-10-06-Analista-TI/curriculos/'
               +familia+'/Curriculo Ana Costa.pdf')
    for familia in ('Base', 'Suporte-Sustentação', 'Sistemas-ERP', 'Infraestrutura')
}


def classificar(caminho):
    """Retorna categoria/precedência ou razão explícita de exclusão."""
    caminho = str(caminho).replace('\\', '/')
    partes = PurePosixPath(caminho).parts
    if not partes or caminho.startswith('/') or ':' in caminho or '..' in partes:
        return None, 'Caminho fora do cofre.'
    normal = normalizar(caminho)
    nomes = normal.split('/')
    if any(p.startswith('.') for p in nomes):
        return None, 'Pasta oculta ou artefato de ferramenta.'
    if 'colinha' in normal:
        return None, 'Roteiro específico de entrevista removido da base geral.'
    if any(re.search(r'(^|[- _])(cache|capturas?|backups?|reprovad[oa]s?|terceiros?|qa)([- _]|$)', p)
           for p in nomes):
        return None, 'Cópia técnica, material reprovado ou de terceiros.'
    if normal in _CANONICAS:
        categoria = _CANONICAS[normal]
        return {'categoria': categoria, 'atualidade': 'referencia',
                'prioridade': 0 if categoria == 'carreira' else 1}, ''
    extensao = PurePosixPath(normal).suffix
    raizes = ('areas/carreira/', 'recursos/oficiais/', 'recursos/conhecimento/', 'projetos/portfolio/')
    nome = nomes[-1]
    curriculo = ('curricul' in nome or 'curriculos' in nomes[:-1]
                 or nome == 'perfil profissional - usuario siqueira.pdf')
    perfil_anexo = normal == 'recursos/anexos/perfil profissional - usuario siqueira.pdf'
    if extensao not in {'.pdf', '.docx'} or not (normal.startswith(raizes) or perfil_anexo) or not curriculo:
        return None, 'Fora das fontes profissionais selecionadas.'
    if normal in CURRICULOS_VIGENTES:
        return {'categoria': 'curriculo', 'atualidade': 'referencia', 'prioridade': 2}, ''
    return {'categoria': 'curriculo', 'atualidade': 'historico', 'prioridade': 3}, ''


def sanitizar(texto):
    if re.search(r'AIza[\w-]{30}|-----BEGIN [A-Z ]*PRIVATE KEY|Bearer\s+[\w.-]{20}'
                 r'|\b(?:ghp_|github_pat_)[A-Za-z0-9_]{20,}|\bAKIA[A-Z0-9]{16}', texto):
        raise FalhaDocumento('Possível segredo; documento não indexado.')
    texto = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[contato omitido]', texto)
    texto = re.sub(r'(?:\+55\s*)?\(?\d{2}\)?\s*9?\d{4}[- .]?\d{4}', '[telefone omitido]', texto)
    return texto.strip()


class _TextoHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []
        self.oculto = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.oculto += 1
        if tag in {'p', 'div', 'li', 'br', 'h1', 'h2', 'h3'}:
            self.partes.append('\n')

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.oculto = max(0, self.oculto-1)

    def handle_data(self, dados):
        if not self.oculto:
            self.partes.append(dados)


def extrair(caminho, bruto):
    if not isinstance(bruto, bytes) or not bruto or len(bruto) > MAXIMO_BYTES:
        raise FalhaDocumento('Documento vazio ou maior que 8 MB.')
    extensao = PurePosixPath(str(caminho).lower()).suffix
    paginas = None
    if extensao == '.pdf':
        from pypdf import PdfReader
        if not bruto.startswith(b'%PDF-'):
            raise FalhaDocumento('PDF inválido.')
        leitor = PdfReader(BytesIO(bruto))
        if leitor.is_encrypted or not 1 <= len(leitor.pages) <= 100:
            raise FalhaDocumento('PDF protegido ou com quantidade de páginas não suportada.')
        trechos = [p.extract_text() or '' for p in leitor.pages]
        if any(len(p.strip()) < 25 for p in trechos):
            raise FalhaDocumento('PDF sem texto completo; OCR necessário.')
        paginas = len(trechos)
        texto = '\n\n'.join(trechos)
    elif extensao == '.docx':
        try:
            with ZipFile(BytesIO(bruto)) as pacote:
                documento = pacote.getinfo('word/document.xml')
                if documento.file_size > MAXIMO_BYTES:
                    raise FalhaDocumento('Conteúdo DOCX excede o limite.')
                conteudo = pacote.read(documento)
                if b'<!DOCTYPE' in conteudo or b'<!ENTITY' in conteudo:
                    raise FalhaDocumento('DOCX contém declaração XML não permitida.')
                raiz = ElementTree.fromstring(conteudo)
                espaco = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                texto = '\n'.join(''.join(p.itertext()) for p in raiz.findall('.//w:p', espaco))
        except (BadZipFile, KeyError, ElementTree.ParseError):
            raise FalhaDocumento('DOCX inválido.') from None
    elif extensao in {'.md', '.txt', '.html', '.htm'}:
        texto = bruto.decode('utf-8-sig', errors='strict')
        if extensao in {'.html', '.htm'}:
            parser = _TextoHTML()
            parser.feed(texto)
            texto = ''.join(parser.partes)
        texto = re.sub(r'\A---\r?\n.*?\r?\n---\r?\n', '', texto, flags=re.S)
    else:
        raise FalhaDocumento('Formato não suportado.')
    if not 25 <= len(texto.strip()) <= MAXIMO_TEXTO:
        raise FalhaDocumento('Texto vazio, incompleto ou maior que o limite.')
    return sanitizar(texto), paginas


def _natureza(categoria, caminho):
    if categoria == 'carreira':
        return 'Referência profissional canônica do Cérebro; preservar ressalvas e períodos de validade.'
    if categoria == 'curriculo' and normalizar(caminho) in CURRICULOS_VIGENTES:
        return 'Base de currículo profissional vigente por família; preservar fatos, datas e limites do Cérebro.'
    if categoria == 'curriculo':
        return 'Versão histórica de currículo do candidato; não substitui declarações atuais nem comprova domínio além do texto.'
    if normalizar(caminho).startswith('projetos/kratos/'):
        return ('Projeto corporativo confidencial; contexto técnico não comprova autoria pessoal '
                'nem tarefas, resultados ou período de participação. Não expor detalhes confidenciais.')
    if normalizar(caminho).startswith('projetos/portfolio/'):
        return 'Documentação de portfólio; distinguir projetos próprios e corporativos pelo trecho citado.'
    return 'Projeto pessoal do candidato; não equivale a experiência profissional em empregador.'


def montar_base(registros, ler, anterior=None):
    """Extrai apenas elegíveis, deduplica e retorna um snapshot determinístico.

    Falhas individuais ficam explícitas. O chamador decide se o snapshot parcial
    pode substituir o anterior e deve persistir com escrita atômica.
    """
    fontes, por_binario, por_texto = [], {}, {}
    falhas, excluidos, copias = [], [], 0
    cache = {f.get('versao'): f for f in (anterior or {}).get('fontes', [])}
    elegiveis = []
    for registro in registros:
        caminho = registro.get('Path', '')
        if registro.get('IsDir'):
            continue
        classe, motivo = classificar(caminho)
        if not classe:
            # Só reporta material parecido com currículo, sem inflar metadados
            # com inventários operacionais que nunca seriam fontes candidatas.
            if 'curricul' in normalizar(caminho) or 'colinha' in normalizar(caminho):
                excluidos.append({'caminho': caminho, 'motivo': motivo})
            continue
        elegiveis.append((classe['prioridade'], caminho, registro, classe))
    for _, caminho, registro, classe in sorted(elegiveis, key=lambda x: (x[0], normalizar(x[1]))):
        try:
            if int(registro.get('Size') or 0) > MAXIMO_BYTES:
                raise FalhaDocumento('Documento maior que 8 MB.')
            bruto = ler(caminho)
            versao = sha256(bruto).hexdigest()
            existente = por_binario.get(versao)
            if existente is None:
                anterior_fonte = cache.get(versao)
                if anterior_fonte and anterior_fonte.get('texto'):
                    texto, paginas = sanitizar(anterior_fonte['texto']), anterior_fonte.get('paginas')
                else:
                    texto, paginas = extrair(caminho, bruto)
                resumo_texto = sha256(' '.join(texto.split()).encode()).hexdigest()
                existente = por_texto.get(resumo_texto)
            if existente is not None:
                if caminho not in existente['origens']:
                    existente['origens'].append(caminho)
                    copias += 1
                por_binario[versao] = existente
                continue
            fonte = dict(id='acervo-'+sha256(caminho.encode()).hexdigest()[:16],
                         nome=PurePosixPath(caminho).name, origem='Cérebro / '+caminho,
                         caminho=caminho, origens=[caminho], versao=versao, texto=texto,
                         natureza=_natureza(classe['categoria'], caminho), editavel=False,
                         modificado=registro.get('ModTime', ''), **classe)
            if paginas:
                fonte['paginas'] = paginas
            fontes.append(fonte)
            por_binario[versao] = fonte
            por_texto[resumo_texto] = fonte
        except Exception as erro:
            # Não propagar erros de transporte/PDF que possam conter conteúdos,
            # URLs assinadas ou cabeçalhos de autenticação.
            motivo = str(erro) if type(erro) is FalhaDocumento else 'Documento não pôde ser lido ou extraído.'
            if len(motivo) > 100 or '\n' in motivo:
                motivo = 'Documento não pôde ser lido ou extraído.'
            falhas.append({'caminho': caminho, 'motivo': motivo})
    material = [{k: v for k, v in f.items() if k != 'modificado'} for f in fontes]
    versao = sha256(json.dumps(material, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]
    return dict(fontes=fontes, versao=versao, atualizado=datetime.now(timezone.utc).isoformat(),
                sincronizacao=dict(documentos=len(fontes),
                    curriculos=sum(f['categoria'] == 'curriculo' for f in fontes),
                    copias=copias, falhas=falhas, excluidos=excluidos))
