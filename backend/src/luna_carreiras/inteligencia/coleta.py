"""GET público limitado, robots respeitado e evidência de origem preservada."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from html import unescape
import ipaddress
import json
import re
import socket
import time
from urllib import error, parse, request, robotparser

from bs4 import BeautifulSoup

from luna_carreiras.inteligencia.perfil import normalizar

AGENTE = "LunaCarreiras/2.0 (leitura pessoal limitada)"
DOMINIOS = ("gupy.io", "inhire.app", "jobs.lever.co", "api.lever.co",
            "boards.greenhouse.io", "job-boards.greenhouse.io", "boards-api.greenhouse.io",
            "betha.com.br", "minasverde.com.br", "nexasistemas.com.br")
LIMITE_BYTES = 2_000_000


class AcessoFonteRecusado(ValueError):
    pass


class EnderecoRedirecionado(AcessoFonteRecusado):
    def __init__(self, endereco: str):
        self.endereco = validar_url(endereco)
        super().__init__("A fonte mudou de endereço; verificar robots do destino.")


def validar_url(url: str, *, resolver: bool = True) -> str:
    partes = parse.urlsplit(url)
    host = (partes.hostname or "").lower().rstrip(".")
    if partes.scheme != "https" or partes.username or partes.password or partes.port not in (None, 443):
        raise AcessoFonteRecusado("Use HTTPS sem credenciais e porta padrão.")
    if not any(host == d or host.endswith("." + d) for d in DOMINIOS):
        raise AcessoFonteRecusado("Domínio fora das fontes públicas verificadas da Luna.")
    if resolver:
        try:
            enderecos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        except OSError:
            raise AcessoFonteRecusado("Não foi possível resolver a fonte pública.") from None
        if not enderecos or any(not ipaddress.ip_address(e[4][0]).is_global for e in enderecos):
            raise AcessoFonteRecusado("Endereço privado/reservado não é fonte de vagas.")
    parametros = [(k, v) for k, v in parse.parse_qsl(partes.query, keep_blank_values=True)
                  if not k.lower().startswith("utm_") and k.lower() not in {"jobboardsource", "source", "ref", "gh_src"}]
    return parse.urlunsplit(("https", host, partes.path or "/", parse.urlencode(parametros), ""))


class RedirecionamentoSeguro(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise EnderecoRedirecionado(newurl)


class LeitorPublico:
    def __init__(self):
        self.robots: dict[str, robotparser.RobotFileParser | bool] = {}
        self.ultima_leitura = 0.0
        self.requisicoes = 0

    def _obter(self, url: str) -> tuple[bytes, str, str]:
        if self.requisicoes >= 30:
            raise AcessoFonteRecusado("Limite de consultas do lote alcançado; retomar em outro lote.")
        validar_url(url)
        time.sleep(max(0, 1.0 - (time.monotonic() - self.ultima_leitura)))
        self.requisicoes += 1
        try:
            consulta = request.Request(url, headers={"User-Agent": AGENTE, "Accept-Encoding": "identity",
                                                     "Accept": "text/html,application/json;q=0.9,text/plain;q=0.8"})
            with request.build_opener(RedirecionamentoSeguro()).open(consulta, timeout=15) as resposta:
                bruto = resposta.read(LIMITE_BYTES + 1)
                if len(bruto) > LIMITE_BYTES:
                    raise AcessoFonteRecusado("A fonte excede o limite seguro de leitura.")
                return bruto, resposta.headers.get_content_type(), validar_url(resposta.url)
        finally:
            self.ultima_leitura = time.monotonic()

    def ler(self, url: str, saltos: int = 0) -> tuple[str, str, str]:
        if saltos > 3:
            raise AcessoFonteRecusado("Limite de redirecionamentos; revisão humana necessária.")
        url = validar_url(url)
        origem = parse.urlsplit(url)
        raiz = parse.urlunsplit((origem.scheme, origem.netloc, "/robots.txt", "", ""))
        if raiz not in self.robots:
            try:
                bruto, _, _ = self._obter(raiz)
                regras = robotparser.RobotFileParser()
                regras.parse(bruto.decode("utf-8", "replace").splitlines())
                self.robots[raiz] = regras
            except error.HTTPError as erro:
                if erro.code in {404, 410}:
                    self.robots[raiz] = True
                else:
                    raise AcessoFonteRecusado("A fonte não permitiu confirmar robots; coleta suspensa.") from None
            except (OSError, TimeoutError):
                raise AcessoFonteRecusado("Robots indisponível; coleta suspensa sem perder dados anteriores.") from None
        regra = self.robots[raiz]
        if regra is not True and not regra.can_fetch(AGENTE, url):
            raise AcessoFonteRecusado("Robots proíbe a coleta desta página; usar revisão humana, sem contorno.")
        try:
            bruto, tipo, final = self._obter(url)
        except EnderecoRedirecionado as destino:
            return self.ler(destino.endereco, saltos + 1)
        except error.HTTPError as erro:
            if erro.code in {401, 403, 429}:
                raise AcessoFonteRecusado("Acesso limitado pela origem; não tentar contornar autenticação ou proteção.") from None
            raise AcessoFonteRecusado("Página indisponível; preservar última evidência e revisar validade.") from None
        if tipo not in {"text/html", "application/json", "text/plain", "application/ld+json"}:
            raise AcessoFonteRecusado("Tipo de documento fora da coleta de vagas.")
        return bruto.decode("utf-8", "replace"), tipo, final


def _data(valor):
    if not isinstance(valor, str) or not valor:
        return None
    try:
        instante = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        return instante if instante.tzinfo else instante.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _objetos(valor):
    if isinstance(valor, dict):
        yield valor
        for filho in valor.values():
            yield from _objetos(filho)
    elif isinstance(valor, list):
        for filho in valor:
            yield from _objetos(filho)


def pertence_escopo(vaga):
    titulo=normalizar(vaga['titulo'])
    if any(t in titulo for t in ('suporte comercial','sdr','suporte a vendas')):
        return False
    return any(t in titulo for t in ('suporte','sistema','infra','tecnico de ti','analista de ti','help desk','desenvolv','backend','fullstack','software'))


def extrair_vagas(html: str, url: str, fonte: dict) -> list[dict]:
    pagina = BeautifulSoup(html, "html.parser")
    objetos = []
    for elemento in pagina.select('script[type="application/ld+json"]'):
        try:
            objetos.extend(_objetos(json.loads(unescape(elemento.string or elemento.get_text()))))
        except (ValueError, TypeError):
            continue
    anuncios = [d for d in objetos if d.get("@type") == "JobPosting" or
                isinstance(d.get("@type"), list) and "JobPosting" in d["@type"]]
    vagas = []
    for anuncio in anuncios:
        titulo = str(anuncio.get("title") or "").strip()
        descricao = BeautifulSoup(str(anuncio.get("description") or ""), "html.parser").get_text("\n", strip=True)
        empregador = anuncio.get("hiringOrganization") or {}
        empresa = str(empregador.get("name") or fonte.get("empresa") or "").strip()
        if not titulo or len(descricao) < 80 or not empresa:
            continue
        origem = anuncio.get("url") or url
        canonico = pagina.select_one('link[rel="canonical"]')
        if canonico and canonico.get("href"):
            origem = parse.urljoin(url, canonico["href"])
        try:
            origem = validar_url(origem, resolver=False)
        except ValueError:
            origem = url
        locais = anuncio.get("jobLocation") or []
        if not isinstance(locais, list):
            locais = [locais]
        paises = [(l.get('address') or {}).get('addressCountry')
                  if isinstance(l, dict) and isinstance(l.get('address'), dict) else None for l in locais]
        candidatos = anuncio.get('applicantLocationRequirements') or []
        if not isinstance(candidatos, list):
            candidatos = [candidatos]
        paises_candidatos = [c.get('name') or c.get('addressCountry') if isinstance(c, dict) else None for c in candidatos]
        local = anuncio.get("jobLocation") or {}
        if isinstance(local, list):
            local = local[0] if local else {}
        endereco = local.get("address") or {} if isinstance(local, dict) else {}
        cidade = endereco.get("addressLocality")
        uf = endereco.get("addressRegion")
        cidade = f"{cidade} - {uf}" if cidade and uf else cidade
        remoto = anuncio.get("jobLocationType") == "TELECOMMUTE"
        modalidade = "Remoto" if remoto else None
        trecho = normalizar(descricao)
        if not remoto:
            if re.search(r"(atuacao|trabalho|vaga|modalidade).{0,25}presencial", trecho):
                modalidade = "Presencial"
            elif re.search(r"(atuacao|trabalho|vaga|modalidade).{0,25}hibrid", trecho):
                modalidade = "Híbrido"
        regime = "CLT" if re.search(r"\bclt\b", trecho) else "PJ" if re.search(r"\bpj\b", trecho) else None
        salario = anuncio.get("baseSalary") or {}
        valor = salario.get("value") or {} if isinstance(salario, dict) else {}
        if not isinstance(valor, dict):
            valor = {}
        unidade = {"MONTH": "mensal", "YEAR": "anual", "HOUR": "hora"}.get(str(valor.get("unitText", "")).upper())
        from luna_carreiras.busca.datas import publicacao
        publicacao_fonte=publicacao(anuncio.get('datePosted'))
        publicada, validade = publicacao_fonte['instante'], _data(anuncio.get("validThrough"))
        agora = datetime.now(timezone.utc)
        contato = re.search(r"(?:curr[íi]culo|candidatura|recrutamento|rh).{0,90}?([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})", descricao, re.I)
        metadados = {"fonte_oficial": fonte.get("oficial") is True,
                     "paises_vaga": paises, "paises_candidatos": paises_candidatos,
                     "publicacao_original":publicacao_fonte['original'],"precisao_publicacao":publicacao_fonte['precisao'],
                     "publicacao_dia":publicacao_fonte['dia'],"natureza_publicacao":"anuncio_da_empresa",
                     "data_fonte_informada": publicacao_fonte['dia'] is not None,
                     "atividade": "anúncio acessível; contratação não confirmada",
                     "termos_coleta": fonte.get("permissao", "Leitura pública sujeita a robots e limites da origem"),
                     "contato_profissional": contato.group(1) if contato else None,
                     "contato_verificado": bool(contato and fonte.get("oficial")),
                     "canal_proprio": fonte.get("canal_proprio", False),
                     "fonte_descoberta": fonte["url"], "fonte_oficial_url": origem}
        vagas.append({"url_canonica": origem, "fonte": fonte["nome"], "empresa": empresa,
                      "titulo": titulo, "descricao": descricao[:30000], "cidade": cidade,
                      "modalidade": modalidade, "nivel": titulo, "regime": regime,
                      "salario_minimo": valor.get("minValue", valor.get("value")),
                      "salario_maximo": valor.get("maxValue", valor.get("value")),
                      "unidade_salario": unidade, "publicada_em": publicada, "valida_ate": validade,
                      "verificada_em": agora, "estado": "encerrada" if validade and validade < agora else "acessivel",
                      "hash_fonte": sha256(json.dumps(anuncio, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                      "metadados": metadados})
    return vagas


def descobrir(fonte: dict, leitor: LeitorPublico | None = None) -> tuple[list[dict], dict]:
    leitor = leitor or LeitorPublico()
    html, _, origem = leitor.ler(fonte["url"])
    vagas = extrair_vagas(html, origem, fonte)
    if vagas:
        return [v for v in vagas if pertence_escopo(v)], {"fonte": fonte["nome"], "consultadas": 1, "situacao": "lida"}
    pagina = BeautifulSoup(html, "html.parser")
    enderecos = []
    for ancora in pagina.select("a[href]"):
        rotulo = normalizar(ancora.get_text(' ', strip=True))
        if rotulo and not any(t in rotulo for t in ('suporte','sistema','infra','tecnico de ti','analista de ti','help desk','desenvolv','backend','fullstack','software')):
            continue
        candidato = parse.urljoin(origem, ancora["href"])
        if not re.search(r"/(jobs?|positions?|vagas?|vacancies)/[^/?#]+", parse.urlsplit(candidato).path):
            continue
        try:
            candidato = validar_url(candidato, resolver=False)
        except ValueError:
            continue
        if candidato not in enderecos:
            enderecos.append(candidato)
    falhas = 0
    for endereco in enderecos[:10]:
        try:
            corpo, _, final = leitor.ler(endereco)
            for vaga in extrair_vagas(corpo, final, fonte):
                if pertence_escopo(vaga):
                    vagas.append(vaga)
        except (AcessoFonteRecusado, OSError, TimeoutError):
            falhas += 1
    return vagas, {"fonte": fonte["nome"], "consultadas": min(10, len(enderecos)) + 1,
                   "falhas": falhas,"limite_atingido":len(enderecos)>10, "situacao": "lida" if vagas else "sem_anuncio_estruturado"}
