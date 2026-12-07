from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def hash_texto(conteudo: str) -> str:
    return sha256(conteudo.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ItemFonte:
    fonte: str
    identificador: str
    versao: str
    titulo: str
    conteudo: str
    caminho: str = ""
    observado_em: datetime = field(default_factory=agora_utc)
    metadados: dict[str, Any] = field(default_factory=dict)

    @property
    def hash_conteudo(self) -> str:
        return hash_texto(self.conteudo)

    @property
    def chave_origem(self) -> tuple[str, str]:
        return self.fonte, self.identificador


@dataclass(frozen=True, slots=True)
class RegistroOrigem:
    fonte: str
    identificador: str
    versao: str
    hash_conteudo: str
    caminho: str
    situacao: str = "atual"
    observado_em: datetime = field(default_factory=agora_utc)


@dataclass(frozen=True, slots=True)
class DocumentoCerebro:
    origem: RegistroOrigem
    titulo: str
    conteudo: str


@dataclass(frozen=True, slots=True)
class Mensagem:
    origem: RegistroOrigem
    assunto: str
    remetente: str
    destinatarios: tuple[str, ...] = ()
    conteudo: str | None = None
    situacao: str = "relevante"


@dataclass(frozen=True, slots=True)
class Pendencia:
    tipo: str
    descricao: str
    origem: tuple[str, str] | None = None
    situacao: str = "aberta"


@dataclass(slots=True)
class Tarefa:
    identificador: str
    tipo: str
    chave_idempotencia: str
    situacao: str = "pendente"
    tentativas: int = 0
    lease_ate: datetime | None = None
    erro_sanitizado: str | None = None


@dataclass(frozen=True, slots=True)
class Compromisso:
    identificador: str
    titulo: str
    inicio: datetime
    fim: datetime
    situacao: str = "confirmado"
    convite: str = "proposta"


@dataclass(frozen=True, slots=True)
class Lembrete:
    compromisso_id: str
    antecedencia_minutos: int
    instante: datetime
    situacao: str = "pendente"
