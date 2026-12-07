from __future__ import annotations

from dataclasses import dataclass, field

from luna_carreiras.dominio.modelos import (
    Compromisso,
    DocumentoCerebro,
    Mensagem,
    Pendencia,
    RegistroOrigem,
    Tarefa,
)


@dataclass(slots=True)
class RepositorioMemoria:
    """Implementação local substituível para testes da Fase A."""

    origens: dict[tuple[str, str], RegistroOrigem] = field(default_factory=dict)
    documentos: list[DocumentoCerebro] = field(default_factory=list)
    mensagens: list[Mensagem] = field(default_factory=list)
    pendencias: list[Pendencia] = field(default_factory=list)
    tarefas: dict[str, Tarefa] = field(default_factory=dict)
    compromissos: dict[str, Compromisso] = field(default_factory=dict)
    auditoria: list[dict[str, str]] = field(default_factory=list)

    def registrar_origem(self, origem: RegistroOrigem) -> None:
        self.origens[(origem.fonte, origem.identificador)] = origem

    def substituir_documento(self, documento: DocumentoCerebro) -> None:
        self.documentos = [
            item
            for item in self.documentos
            if item.origem.identificador != documento.origem.identificador
            or item.origem.fonte != documento.origem.fonte
        ]
        self.documentos.append(documento)

    def adicionar_mensagem(self, mensagem: Mensagem) -> None:
        if not any(
            item.origem.fonte == mensagem.origem.fonte
            and item.origem.identificador == mensagem.origem.identificador
            for item in self.mensagens
        ):
            self.mensagens.append(mensagem)

    def adicionar_pendencia(self, pendencia: Pendencia) -> None:
        self.pendencias.append(pendencia)

    def registrar_auditoria(self, evento: str, detalhe: str) -> None:
        self.auditoria.append({"evento": evento, "detalhe": detalhe})
