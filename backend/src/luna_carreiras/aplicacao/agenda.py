from __future__ import annotations

from datetime import datetime, timedelta

from luna_carreiras.adaptadores.persistencia import RepositorioMemoria
from luna_carreiras.dominio.erros import ErroLuna
from luna_carreiras.dominio.modelos import Compromisso, Lembrete


class ConflitoAgenda(ErroLuna):
    pass


class GerenciadorAgenda:
    def __init__(self, repositorio: RepositorioMemoria):
        self.repositorio = repositorio

    def criar(self, compromisso: Compromisso) -> Compromisso:
        if compromisso.fim <= compromisso.inicio:
            raise ErroLuna("O fim do compromisso deve ser posterior ao início.")
        if self._conflita(compromisso):
            raise ConflitoAgenda("Existe outro compromisso no mesmo intervalo.")
        self.repositorio.compromissos[compromisso.identificador] = compromisso
        return compromisso

    def cancelar(self, identificador: str) -> None:
        atual = self.repositorio.compromissos[identificador]
        self.repositorio.compromissos[identificador] = Compromisso(
            atual.identificador,
            atual.titulo,
            atual.inicio,
            atual.fim,
            situacao="cancelado",
            convite=atual.convite,
        )

    def lembretes(self, compromisso: Compromisso) -> tuple[Lembrete, ...]:
        return tuple(
            Lembrete(
                compromisso_id=compromisso.identificador,
                antecedencia_minutos=minutos,
                instante=compromisso.inicio - timedelta(minutes=minutos),
            )
            for minutos in (1440, 120, 30)
        )

    def _conflita(self, candidato: Compromisso) -> bool:
        return any(
            outro.situacao != "cancelado"
            and candidato.inicio < outro.fim
            and candidato.fim > outro.inicio
            for outro in self.repositorio.compromissos.values()
        )
