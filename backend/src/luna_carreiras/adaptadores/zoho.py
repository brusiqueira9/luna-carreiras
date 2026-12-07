from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any
import ast
import json
import urllib.request

from luna_carreiras.dominio.erros import FonteNaoConfigurada, OperacaoExternaBloqueada
from luna_carreiras.dominio.modelos import ItemFonte


@dataclass(frozen=True, slots=True)
class PoliticaZohoSomenteLeitura:
    operacoes_permitidas: frozenset[str] = frozenset({"listar", "ler"})

    def verificar(self, operacao: str) -> None:
        if operacao not in self.operacoes_permitidas:
            raise OperacaoExternaBloqueada(
                f"Operação Zoho bloqueada na Entrega 1: {operacao}."
            )


class AdaptadorZohoMail:
    """Seam do cliente Zoho; não acessa token real durante a Fase A."""

    nome = "zoho-mail"

    def __init__(self, caminho_configuracao: Path | None = None):
        self.caminho_configuracao = caminho_configuracao
        self.politica = PoliticaZohoSomenteLeitura()

    def validar_referencia(self) -> bool:
        """Valida somente a presença de uma referência, nunca o conteúdo."""
        if self.caminho_configuracao is None:
            raise FonteNaoConfigurada("Configuração Zoho ausente.")
        return self.caminho_configuracao.exists()

    def listar(self, cursor: str | None = None):
        self.politica.verificar("listar")
        del cursor
        raise FonteNaoConfigurada(
            "Cliente Zoho real bloqueado até autorização da Fase B."
        )

    def escrever(self, operacao: str) -> None:
        self.politica.verificar(operacao)


class ClienteZohoExistente:
    """Fachada somente leitura para o cliente OAuth já existente no HomeLab."""

    nome = "zoho-mail"

    def __init__(self, caminho_script: Path, limite: int = 100):
        if not caminho_script.is_file():
            raise FonteNaoConfigurada("Cliente Zoho existente não encontrado.")
        self.caminho_script = caminho_script
        self.limite = limite

    def _carregar_modulo(self) -> ModuleType:
        especificacao = importlib.util.spec_from_file_location(
            "luna_zoho_cliente_existente", self.caminho_script
        )
        if especificacao is None or especificacao.loader is None:
            raise FonteNaoConfigurada("Não foi possível carregar o cliente Zoho existente.")
        modulo = importlib.util.module_from_spec(especificacao)
        especificacao.loader.exec_module(modulo)
        return modulo

    def listar_itens(
        self, cursor: str | None = None
    ) -> tuple[tuple[ItemFonte, ...], str | None]:
        modulo = self._carregar_modulo()
        listar = getattr(modulo, "listar_mensagens", None)
        if not callable(listar):
            raise FonteNaoConfigurada("Cliente Zoho sem operação de leitura compatível.")
        estado = json.loads(cursor) if cursor and cursor.startswith('{') else {'desde': cursor, 'inicio': 0}
        desde = estado.get('desde')
        inicio = int(estado.get('inicio', 0))
        # Reutiliza a renovação protegida existente; somente GET na caixa postal.
        arvore = ast.parse(self.caminho_script.read_text(encoding='utf-8'))
        funcao = next(n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name=='listar_mensagens')
        conta = next(n.value.value for n in funcao.body if isinstance(n, ast.Assign)
                     and any(isinstance(a,ast.Name) and a.id=='conta' for a in n.targets)
                     and isinstance(n.value,ast.Constant))
        token = modulo.obter_token()
        mensagens = []
        terminou = False
        cursor_data = _parse_datahora(desde) if desde else None
        maior_cursor = _parse_datahora(estado['maior']) if estado.get('maior') else cursor_data
        for _ in range(5):
            url = f'https://mail.zoho.com/api/accounts/{conta}/messages/view?start={inicio}&limit={self.limite}'
            requisicao = urllib.request.Request(url, headers={'Authorization': f'Zoho-oauthtoken {token}'})
            with urllib.request.urlopen(requisicao, timeout=20) as resposta:
                pagina = json.load(resposta).get('data', [])
            if not isinstance(pagina,list): raise ValueError('Resposta Zoho inválida.')
            mensagens.extend(pagina)
            inicio += len(pagina)
            antigas = cursor_data and any(_parse_datahora(m.get('receivedTime')) < cursor_data for m in pagina)
            if len(pagina)<self.limite or antigas:
                terminou=True
                break
        if not isinstance(mensagens, list):
            raise ValueError("Resposta Zoho inválida para leitura de mensagens.")
        itens: list[ItemFonte] = []
        for mensagem in mensagens:
            if not isinstance(mensagem, dict):
                continue
            identificador = str(mensagem.get("messageId") or "").strip()
            if not identificador:
                continue
            observado = _parse_datahora(mensagem.get("receivedTime"))
            if cursor_data is not None and observado < cursor_data:
                continue
            if maior_cursor is None or observado > maior_cursor:
                maior_cursor = observado
            assunto = str(mensagem.get("subject") or "(sem assunto)")
            resumo = str(mensagem.get("summary") or "")
            remetente = str(mensagem.get("fromAddress") or "")
            destinatario = str(mensagem.get("toAddress") or "")
            itens.append(
                ItemFonte(
                    fonte=self.nome,
                    identificador=identificador,
                    versao=observado.isoformat(),
                    titulo=assunto,
                    conteudo=resumo,
                    caminho=str(mensagem.get("folderId") or ""),
                    observado_em=observado,
                    metadados={
                        "relevancia": _classificar_relevancia(assunto, resumo),
                        "remetente": remetente,
                        "destinatarios": (destinatario,) if destinatario else (),
                    },
                )
            )
        novo = {'desde': maior_cursor.isoformat() if maior_cursor else desde, 'inicio':0} if terminou else {
            'desde':desde, 'inicio':inicio, 'maior':maior_cursor.isoformat() if maior_cursor else None}
        return tuple(itens), json.dumps(novo,sort_keys=True)


def _parse_datahora(valor: Any) -> datetime:
    if valor is None or valor == "":
        return datetime.now(timezone.utc)
    if isinstance(valor, (int, float)) or (isinstance(valor, str) and valor.isdigit()):
        numero = float(valor)
        if numero > 100_000_000_000:
            numero /= 1000
        return datetime.fromtimestamp(numero, tz=timezone.utc)
    texto = str(valor).replace("Z", "+00:00")
    resultado = datetime.fromisoformat(texto)
    return resultado if resultado.tzinfo else resultado.replace(tzinfo=timezone.utc)


def _classificar_relevancia(assunto: str, resumo: str) -> str:
    texto = f"{assunto} {resumo}".casefold()
    relevantes = (
        "vaga", "vagas", "recrut", "entrevista", "candidatura", "processo seletivo",
        "seleção", "trabalho", "carreira", "job", "talent", "hiring",
    )
    nao_relevantes = (
        "newsletter", "unsubscribe", "marketing", "promoção", "promocao", "boleto",
        "fatura", "recibo", "receipt", "oferta comercial",
    )
    if any(palavra in texto for palavra in nao_relevantes):
        return "nao_relevante"
    if any(palavra in texto for palavra in relevantes):
        return "relevante"
    return "ambigua"
