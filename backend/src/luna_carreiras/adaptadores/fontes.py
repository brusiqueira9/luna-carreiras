from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from luna_carreiras.dominio.erros import OperacaoExternaBloqueada
from luna_carreiras.dominio.modelos import ItemFonte


class AdaptadorFonteLeitura(Protocol):
    nome: str

    def listar(self, cursor: str | None = None) -> tuple[ItemFonte, ...]: ...

    def ler(self, identificador: str) -> ItemFonte: ...


@dataclass(slots=True)
class AdaptadorFonteFixture:
    """Fonte controlada para testes; nunca simula escrita externa."""

    nome: str
    itens: tuple[ItemFonte, ...]

    def listar(self, cursor: str | None = None) -> tuple[ItemFonte, ...]:
        del cursor
        return self.itens

    def ler(self, identificador: str) -> ItemFonte:
        for item in self.itens:
            if item.identificador == identificador:
                return item
        raise KeyError(identificador)

    def escrever(self, *_args: object, **_kwargs: object) -> None:
        raise OperacaoExternaBloqueada(
            f"A fonte {self.nome} é somente leitura na Entrega 1."
        )


def negar_escrita_externa(nome_fonte: str, operacao: str) -> None:
    raise OperacaoExternaBloqueada(
        f"Operação externa bloqueada: fonte={nome_fonte}, operação={operacao}."
    )
