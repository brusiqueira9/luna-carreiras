"""Matriz DEC-019: pesos protegidos; rubrica explícita e intervalos conservadores."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import re

from luna_carreiras.inteligencia.perfil import PerfilComprovado, CAMINHO_POLITICA, normalizar

PESOS = {"tecnica": 30, "senioridade": 20, "localizacao": 15,
         "confiabilidade": 15, "acesso_humano": 10, "condicoes": 10}
REGIAO = ("varginha", "tres pontas", "santana da vargem", "boa esperanca", "alfenas", "lavras",
          "tres coracoes", "pocos de caldas", "pouso alegre", "itajuba", "machado", "guaxupe")
TERMOS = {
    "Suporte a usuários": ("suporte", "atendimento", "help desk"),
    "ERP": ("erp", "siagri", "sistemas corporativos"),
    "SQL": ("sql",),
    "Oracle": ("oracle",), "Firebird": ("firebird",), "MySQL": ("mysql",),
    "Windows Server": ("windows server",), "Linux": ("linux", "debian"),
    "Docker": ("docker",), "Redes": ("redes", "dns", "dhcp"),
    "Active Directory": ("active directory",), "APIs REST": ("api", "apis", "rest", "integracoes"),
    "React": ("react",), "Node.js": ("node.js", "nodejs"), "TypeScript": ("typescript",),
    "Zabbix": ("zabbix",), "Grafana": ("grafana",), "Python": ("python",),
    "Kubernetes": ("kubernetes",), "AWS": ("aws",), "Azure": ("azure",),
    "ITIL": ("itil",), "ServiceNow": ("servicenow",), "Protheus": ("protheus", "advpl"),
    "Microsoft 365": ("microsoft 365", "office365", "office 365", "m365"),
    "TOTVS": ("totvs",), "Sankhya": ("sankhya",), "SQL Server": ("sql server", "sqlserver"),
    "Java": ("java",), "SAP": ("sap",), "Tasy": ("tasy",),
}


def familia_da_vaga(titulo: str, descricao: str) -> str:
    texto = normalizar(titulo)
    if any(t in texto for t in ("erp", "sistema", "aplicac", "implantac")):
        return "Sistemas/ERP"
    if any(t in texto for t in ("infra", "redes", "servidor", "seguranca")):
        return "Infraestrutura/TI"
    if any(t in texto for t in ("desenvolv", "developer", "programador", "fullstack")):
        return "Desenvolvimento/Integrações"
    return "Suporte/Sustentação"


def extrair_requisitos(descricao: str, perfil: PerfilComprovado) -> list[dict]:
    texto = normalizar(descricao)
    # Evita confundir banco genérico com um produto que exige evidência própria.
    exigencias = []
    partes = []
    secao = ""
    for linha in texto.splitlines():
        if any(t in linha for t in ("requisitos", "qualificacoes", "o que buscamos", "o que esperamos")):
            secao = "requisitos"
        elif any(t in linha for t in ("responsabilidades", "atribuicoes", "beneficios", "informacoes adicionais")):
            secao = ""
        for parte in re.split(r"[.;]", linha):
            partes.append((parte, secao == "requisitos" or any(t in parte for t in ("obrigatorio", "exigido", "requisito"))))
    for nome, termos in TERMOS.items():
        partes_encontradas = [(p, obrigatorio) for p, obrigatorio in partes if any(re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", p) for t in termos)]
        if not partes_encontradas:
            continue
        parte, obrigatorio = min(partes_encontradas, key=lambda p: (not p[1], len(p[0])))
        desejavel = any(t in parte for t in ("desejavel", "diferencial", "sera um diferencial"))
        profissional = any(t in parte for t in ("experiencia", "atuacao", "dominio", "avancado")) and not desejavel
        provas = perfil.corresponder(termos, profissional=profissional)
        # Produtos não equivalem à família: SQL não comprova SQL Server; ERP não comprova Protheus.
        if nome in {"SQL Server", "Protheus", "TOTVS", "Sankhya", "SAP", "Tasy", "Kubernetes", "AWS", "Azure", "Python", "Microsoft 365"}:
            provas = [p for p in provas if p.natureza == "profissional"]
        exigencias.append({"requisito": nome, "trecho": parte.strip()[:450],
                           "obrigatorio": obrigatorio and not desejavel, "profissional_exigido": profissional,
                           "atendido": bool(provas), "evidencias": [p.publico() for p in provas[:3]]})
    return exigencias


def _dimensao(nome: str, minimo: int, maximo: int, justificativa: str, evidencias: list | None = None) -> dict:
    if not 0 <= minimo <= maximo <= PESOS[nome]:
        raise ValueError("Rubrica fora dos pesos protegidos da DEC-019.")
    return {"nome": nome, "peso": PESOS[nome], "minimo": minimo, "maximo": maximo,
            "justificativa": justificativa, "evidencias": evidencias or []}


def classe_score(valor: int) -> str:
    return "A" if valor >= 80 else "B" if valor >= 65 else "C" if valor >= 50 else "D"


def avaliar(oportunidade: dict, perfil: PerfilComprovado, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    politica = perfil.documentos[CAMINHO_POLITICA]
    linhas = re.findall(r"^\|\s*([^|]+)\|\s*(\d+)\s*\|", normalizar(politica["conteudo"]), re.M)
    tabela = {nome.strip(): int(peso) for nome, peso in linhas}
    rotulos = ("aderencia tecnica", "compatibilidade de senioridade", "modalidade/localizacao",
               "confiabilidade e atualidade", "possibilidade de contato", "salario/condicoes")
    for rotulo, peso in zip(rotulos, PESOS.values()):
        if not any(nome.startswith(rotulo) and valor == peso for nome, valor in tabela.items()):
            raise ValueError("A política sincronizada diverge dos pesos aprovados; revisão necessária.")
    titulo = oportunidade["titulo"]
    descricao = oportunidade["descricao"]
    texto = normalizar(titulo + "\n" + descricao)
    requisitos = extrair_requisitos(descricao, perfil)
    obrigatorios = [r for r in requisitos if r["obrigatorio"]]
    lacunas = [r["requisito"] for r in obrigatorios if not r["atendido"]]
    incertezas: list[str] = []
    impedimentos: list[str] = []
    if (oportunidade.get('metadados') or {}).get('fonte_busca_id') in ('remotive','jobicy') and not oportunidade['metadados'].get('restricao_brasil_confirmada'):
        impedimentos.append('Elegibilidade geográfica para residente no Brasil precisa de confirmação na origem.')
    if re.search(r'(fluen\w*|advanced|proficien\w*|excellent|native).{0,35}english|english.{0,35}(fluen\w*|advanced|proficien\w*|excellent|native)',texto):
        impedimentos.append('Inglês exigido acima do nível documentado; não preparar alegação de proficiência.')
    dimensoes = []
    correspondencias = sum(r["atendido"] for r in obrigatorios)
    if obrigatorios:
        pontos = round(30 * correspondencias / len(obrigatorios))
        dimensoes.append(_dimensao("tecnica", pontos, pontos,
            f"{correspondencias}/{len(obrigatorios)} requisitos técnicos identificados com evidência específica; leitura humana da lista continua necessária.", requisitos))
    else:
        dimensoes.append(_dimensao("tecnica", 0, 30, "Requisitos técnicos não identificados com segurança; avaliar descrição integral."))
        incertezas.append("Requisitos técnicos precisam de revisão.")
    if lacunas:
        impedimentos.append("Obrigatórios sem evidência: " + ", ".join(lacunas))
    if re.search(r"ingles.{0,35}(intermediario|avancado|fluente|bilingue)", texto) and not re.search(r"ingles.{0,45}(desejavel|diferencial)", texto):
        impedimentos.append("Inglês exigido acima do nível documentado; não preparar alegação de proficiência.")
    nivel = normalizar(oportunidade.get("nivel") or titulo)
    if re.search(r"\b(jr|junior|pleno|assistente|tecnico)\b", nivel):
        dimensoes.append(_dimensao("senioridade", 20, 20, "Nível júnior/pleno/técnico compatível como posicionamento; os requisitos específicos permanecem na matriz."))
    elif any(n in nivel for n in ("senior", "especialista", "coordenador", "gerente", "lider")):
        dimensoes.append(_dimensao("senioridade", 0, 10, "Escopo sênior/gestão exige comprovação específica, sem promoção automática da experiência."))
        impedimentos.append("Senioridade avançada sem comprovação específica.")
    else:
        dimensoes.append(_dimensao("senioridade", 0, 20, "Senioridade não informada; não inferir pelo título Analista."))
        incertezas.append("Senioridade a confirmar.")
    cidade = normalizar(oportunidade.get("cidade") or "")
    regional = any(re.search(r"\b" + re.escape(c) + r"\b", cidade) for c in REGIAO)
    modalidade = normalizar(oportunidade.get("modalidade") or "")
    if "remot" in modalidade:
        dimensoes.append(_dimensao("localizacao", 12, 12, "Remoto informado na origem; DEC-019 mantém regional como prioridade."))
    elif regional:
        dimensoes.append(_dimensao("localizacao", 8, 15, "Cidade do Sul de Minas verificada; trajeto rodoviário, frequência e eventual mudança não confirmados."))
        incertezas.append("Logística e deslocamento a confirmar; nenhuma distância foi estimada.")
    else:
        dimensoes.append(_dimensao("localizacao", 0, 15, "Modalidade/localização ou condições de mudança precisam de confirmação."))
        incertezas.append("Localização/modalidade e mudança a confirmar.")
    metadados = oportunidade.get("metadados", {})
    oficial = metadados.get("fonte_oficial") is True
    publicada = oportunidade.get("publicada_em")
    if isinstance(publicada, str):
        try:
            publicada = datetime.fromisoformat(publicada.replace("Z", "+00:00"))
        except ValueError:
            publicada = None
    idade = (agora - publicada).days if publicada and publicada.tzinfo else None
    atual = idade is not None and 0 <= idade <= 7
    confiabilidade = "alta" if oficial and atual else "média" if oficial else "informações insuficientes"
    minimo, maximo = (15, 15) if oficial and atual else (8, 12) if oficial else (0, 8)
    dimensoes.append(_dimensao("confiabilidade", minimo, maximo,
        "Fonte oficial e publicação nos últimos sete dias." if oficial and atual else
        "Fonte consultada; data/atividade de contratação não inteiramente confirmadas. Página acessível não comprova vaga financiada.",
        [{"url": oportunidade["url_canonica"], "verificada_em": str(oportunidade["verificada_em"]), "publicada_em": str(publicada) if publicada else None}]))
    if not atual:
        incertezas.append("Recência fora de sete dias ou data ausente; atividade não confirmada.")
    contato = metadados.get("contato_profissional")
    if contato and metadados.get("contato_verificado") is True:
        acesso, pontos = "A", 10
        justificativa = "Canal profissional direto explicitamente publicado e vinculado à origem; nenhum contato foi enviado."
    elif metadados.get("recrutador_identificado") or metadados.get("canal_proprio"):
        acesso, pontos = "B", 6
        justificativa = "Responsável ou formulário próprio identificável; contato efetivado não comprovado."
    elif any(h in oportunidade["url_canonica"] for h in ("gupy.io", "inhire.app", "solides", "greenhouse", "lever.co", "pandape")):
        acesso, pontos = "C", 3
        justificativa = "ATS predominante; nenhum responsável/canal humano direto confirmado."
    else:
        acesso, pontos = "D", 0
        justificativa = "Canal humano ainda não confirmado; não inferir recrutador nem contato."
    dimensoes.append(_dimensao("acesso_humano", pontos, pontos, justificativa,
        [{"canal": contato}] if contato else []))
    regime = normalizar(oportunidade.get("regime") or "")
    minimo_salarial = oportunidade.get("salario_minimo")
    unidade = oportunidade.get("unidade_salario")
    if minimo_salarial is not None and unidade == "mensal" and regime in {"clt", "pj"} and (regional or "remot" in modalidade):
        piso = 3500 if regime == "clt" else 5500
        maximo_salarial = oportunidade.get("salario_maximo") or minimo_salarial
        if float(maximo_salarial) < piso:
            pontos = 0
            impedimentos.append("Faixa publicada abaixo do piso aplicável; não negociar ou inventar valor.")
        else:
            pontos = 10 if float(minimo_salarial) >= piso else 5
        dimensoes.append(_dimensao("condicoes", pontos, pontos, "Faixa e regime publicados comparados ao piso interno; logística regional ainda pode exigir revisão."))
    else:
        dimensoes.append(_dimensao("condicoes", 0, 10, "Remuneração/regime/logística não permitem concluir condições; salário ausente não é rejeição automática."))
        incertezas.append("Condições e remuneração a confirmar; não divulgar pretensão sem solicitação.")
    minimo = sum(d["minimo"] for d in dimensoes)
    maximo = sum(d["maximo"] for d in dimensoes)
    return {"versao_politica": "DEC-019:" + politica["hash_conteudo"], "politica_origem_id": politica["origem_id"],
            "rubrica": "luna-e2-v1", "minimo": minimo, "maximo": maximo,
            "classe_score": classe_score(minimo), "classe_potencial": classe_score(maximo),
            "classe_aderencia": "C — obrigatórios pendentes" if impedimentos else "B — aderência com revisão" if incertezas else "A — aderência comprovada",
            "acesso_humano": acesso, "contato_realizado": False,
            "confiabilidade": confiabilidade, "regional": regional,
            "familia": familia_da_vaga(titulo, descricao), "dimensoes": dimensoes,
            "incertezas": incertezas, "impedimentos": impedimentos, "requisitos": requisitos,
            "avaliada_em": agora.isoformat(), "envio_autorizado": False}
