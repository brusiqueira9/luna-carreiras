from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass, field
from typing import Any

from luna_carreiras.adaptadores.persistencia import RepositorioMemoria
from luna_carreiras.observabilidade.sanitizacao import sanitizar_log


@dataclass(frozen=True, slots=True)
class Requisicao:
    metodo: str
    caminho: str
    corpo: bytes = b""
    cabecalhos: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Resposta:
    status: int
    corpo: dict[str, Any]
    cabecalhos: dict[str, str] = field(default_factory=dict)


class VerificadorHmac:
    def __init__(self, segredo: str, tolerancia_segundos: int = 300):
        self.segredo = segredo.encode("utf-8")
        self.tolerancia_segundos = tolerancia_segundos
        self._nonces: set[str] = set()

    def verificar(self, requisicao: Requisicao, agora: int | None = None) -> bool:
        timestamp = self._cabecalho(requisicao, "X-Luna-Timestamp")
        nonce = self._cabecalho(requisicao, "X-Luna-Nonce")
        assinatura = self._cabecalho(requisicao, "X-Luna-Signature")
        try:
            instante = int(timestamp)
        except ValueError:
            return False
        agora = int(time.time()) if agora is None else agora
        if not nonce or nonce in self._nonces or abs(agora - instante) > self.tolerancia_segundos:
            return False
        mensagem = b".".join((timestamp.encode(), nonce.encode(), requisicao.corpo))
        esperada = hmac.new(self.segredo, mensagem, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(esperada, assinatura):
            return False
        self._nonces.add(nonce)
        return True

    @staticmethod
    def _cabecalho(requisicao: Requisicao, nome: str) -> str:
        nome_normalizado = nome.lower()
        return next(
            (valor for chave, valor in requisicao.cabecalhos.items() if chave.lower() == nome_normalizado),
            "",
        )


class AplicacaoHttp:
    """Fachada HTTP fina sobre os módulos de aplicação."""

    def __init__(self, repositorio: RepositorioMemoria | None = None):
        self.repositorio = repositorio or RepositorioMemoria()
        self._idempotencias: set[str] = set()

    def atender(self, requisicao: Requisicao, verificador: VerificadorHmac | None = None) -> Resposta:
        if requisicao.metodo == "GET":
            return self._leitura(requisicao.caminho)
        if requisicao.caminho.startswith("/api/interno/"):
            if verificador is None or not verificador.verificar(requisicao):
                return Resposta(401, {"erro": "autenticacao_interna_invalida"})
            chave = self._cabecalho_idempotencia(requisicao).strip()
            if not chave or len(chave) > 200:
                return Resposta(400, {"erro": "chave_idempotencia_obrigatoria"})
            if chave in self._idempotencias:
                return Resposta(200, {"situacao": "tarefa_ja_agendada", "idempotente": True})
            self._idempotencias.add(chave)
            return Resposta(202, {"situacao": "tarefa_agendada", "idempotente": True})
        return Resposta(405, {"erro": "operacao_nao_permitida_na_entrega_1"})

    @staticmethod
    def _cabecalho_idempotencia(requisicao: Requisicao) -> str:
        nome_normalizado = "x-luna-idempotency-key"
        return next(
            (valor for chave, valor in requisicao.cabecalhos.items() if chave.lower() == nome_normalizado),
            "",
        )

    def _leitura(self, caminho: str) -> Resposta:
        if caminho == "/api/saude":
            return Resposta(200, {"situacao": "operacional", "fontes": "somente_leitura"})
        if caminho == "/api/painel/resumo":
            return Resposta(
                200,
                {
                    "prioridades": [],
                    "entrevistas": [],
                    "mensagens_importantes": len(self.repositorio.mensagens),
                    "pendencias": len(self.repositorio.pendencias),
                    "tarefas": len(self.repositorio.tarefas),
                },
            )
        if caminho == "/api/candidaturas":
            return Resposta(200, {"itens": []})
        if caminho == "/api/processos-seletivos":
            return Resposta(200, {"itens": []})
        if caminho == "/api/comunicacoes":
            return Resposta(
                200,
                {"itens": [{"assunto": mensagem.assunto} for mensagem in self.repositorio.mensagens]},
            )
        if caminho == "/api/cerebro/situacao":
            return Resposta(200, {"situacao": "aguardando_configuracao_somente_leitura"})
        if caminho == "/api/tarefas":
            return Resposta(200, {"itens": list(self.repositorio.tarefas.values())})
        if caminho == "/api/pendencias":
            return Resposta(200, {"itens": list(self.repositorio.pendencias)})
        if caminho == "/api/auditoria":
            return Resposta(200, {"itens": self.repositorio.auditoria})
        if caminho == "/api/agenda":
            return Resposta(200, {"itens": list(self.repositorio.compromissos.values())})
        return Resposta(404, {"erro": "rota_nao_encontrada"})

    @staticmethod
    def sanitizar_erro(erro: Exception) -> str:
        return sanitizar_log(f"tipo={type(erro).__name__};mensagem={erro}")
