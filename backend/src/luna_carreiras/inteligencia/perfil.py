"""Le evidencias especificas sincronizadas; estilo e anuncios nao viram fatos."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import re
import unicodedata

RAIZ_CARREIRA = "Áreas/Carreira/"
CAMINHO_BASES = RAIZ_CARREIRA + "Bases de currículo.md"
CAMINHO_COMPETENCIAS = RAIZ_CARREIRA + "Competências e habilidades profissionais.md"
CAMINHO_FORMACAO = RAIZ_CARREIRA + "Formação acadêmica de Ana Costa.md"
CAMINHO_EXPERIENCIA = RAIZ_CARREIRA + "Experiência profissional na AgroCP.md"
CAMINHO_AUTONOMO = RAIZ_CARREIRA + "Experiência profissional autônoma em TI.md"
CAMINHO_PROTOCOLO = RAIZ_CARREIRA + "Protocolo de candidatura.md"
CAMINHO_MODELO = "Recursos/Oficiais/Curriculo_Usuário_Siqueira_Design_Original.html"
CAMINHO_POLITICA = "Administração/Registros/DEC-019 - prioridade a contratação verificável e canais diretos.md"
CAMINHOS_PROFISSIONAIS = (
    CAMINHO_BASES, CAMINHO_COMPETENCIAS, CAMINHO_FORMACAO, CAMINHO_EXPERIENCIA,
    CAMINHO_AUTONOMO, CAMINHO_PROTOCOLO, CAMINHO_MODELO,
    RAIZ_CARREIRA + "2026-10-28-Aprendizados-Entrevista-RH-Imperio.md",
)


def normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold()) if not unicodedata.combining(c))


@dataclass(frozen=True)
class Evidencia:
    id: str
    texto: str
    natureza: str
    caminho: str
    origem_id: str
    versao: str

    def publico(self) -> dict:
        return {"id": self.id, "texto": self.texto, "natureza": self.natureza,
                "caminho": self.caminho, "origem_id": self.origem_id, "versao": self.versao}


class PerfilComprovado:
    def __init__(self, documentos: dict[str, dict]):
        self.documentos = documentos
        faltantes = [p for p in (*CAMINHOS_PROFISSIONAIS, CAMINHO_POLITICA) if p not in documentos]
        if faltantes:
            raise ValueError("Fontes profissionais ainda não sincronizadas; atualize o Cérebro antes de preparar.")
        self.bases = documentos[CAMINHO_BASES]["conteudo"]
        self.evidencias: list[Evidencia] = []
        self.atribuicoes: dict[str, list[Evidencia]] = {}
        for cargo, trecho in re.findall(r"^### ([^\n]+)\n(.*?)(?=^### |^## |\Z)", self.bases.replace('\r\n','\n'), re.M | re.S):
            if "suporte" not in normalizar(cargo) and "tecnico de ti" not in normalizar(cargo):
                continue
            itens = [self._evidencia(linha[2:].strip(), "profissional", CAMINHO_BASES)
                     for linha in trecho.splitlines() if linha.startswith("- ")]
            if itens:
                self.atribuicoes[cargo.strip()] = itens
                self.evidencias.extend(itens)
        self.resumos = {normalizar(chave): texto.strip() for chave, texto in
                        re.findall(r"^- \*\*(.+?):\*\* (.+)$", self.bases, re.M)}
        competencias = documentos[CAMINHO_COMPETENCIAS]["conteudo"]
        inventario = competencias.split("## Inventário por categoria", 1)[-1].split("## Forma original", 1)[0]
        for linha in inventario.splitlines():
            if linha.startswith("- "):
                texto = linha[2:].strip().replace("**", "")
                natureza = "estudo" if "por estudo" in texto or texto.startswith("Zabbix:") else "declarada"
                self.evidencias.append(self._evidencia(texto, natureza, CAMINHO_COMPETENCIAS))
        declaracoes = competencias.split("### Experiência profissional informada em formulários", 1)[-1]
        for linha in competencias.splitlines():
            if linha.startswith('- **Confirmação direta') and 'MySQL em desenvolvimento e integrações' in linha:
                self.evidencias.append(self._evidencia(linha[2:].replace('**','').strip(),'profissional',CAMINHO_COMPETENCIAS))
        for linha in declaracoes.splitlines():
            if linha.startswith("- **") and not any(t in normalizar(linha) for t in ("python", "infraestrutura:")):
                self.evidencias.append(self._evidencia(linha[2:].replace("**", "").strip(), "profissional", CAMINHO_COMPETENCIAS))
        for linha in documentos[CAMINHO_FORMACAO]["conteudo"].splitlines():
            if linha.startswith("- "):
                self.evidencias.append(self._evidencia(linha[2:].strip(), "formacao", CAMINHO_FORMACAO))
        if not self.atribuicoes or not self.resumos:
            raise ValueError("Estrutura das bases profissionais mudou; revisão necessária.")

    def _evidencia(self, texto: str, natureza: str, caminho: str) -> Evidencia:
        d = self.documentos[caminho]
        identificador = sha256((d["origem_id"] + texto).encode()).hexdigest()[:24]
        return Evidencia(identificador, texto, natureza, caminho, d["origem_id"], d["versao"])

    def corresponder(self, termos: tuple[str, ...], profissional: bool = False) -> list[Evidencia]:
        return [e for e in self.evidencias
                if (not profissional or e.natureza == "profissional")
                and any(re.search(r"(?<!\w)" + re.escape(normalizar(t)) + r"(?!\w)", normalizar(e.texto)) for t in termos)]

    def fontes(self) -> list[dict]:
        return [{"caminho": p, "origem_id": d["origem_id"], "versao": d["versao"], "hash": d["hash_conteudo"]}
                for p, d in self.documentos.items()]

    def resumo(self, familia: str) -> str:
        chave = {"Suporte/Sustentação": "suporte / sustentacao", "Sistemas/ERP": "sistemas / erp",
                 "Infraestrutura/TI": "infraestrutura", "Desenvolvimento/Integrações": "integracoes"}.get(familia, "base")
        return self.resumos.get(chave, self.resumos["base"])
