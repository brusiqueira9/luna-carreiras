from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from luna_carreiras.adaptadores.persistencia import RepositorioMemoria
from luna_carreiras.dominio.erros import IdempotenciaViolada
from luna_carreiras.dominio.modelos import Tarefa
from luna_carreiras.observabilidade.sanitizacao import sanitizar_log


class FilaPersistente:
    """Interface de fila; a implementação de produção usará PostgreSQL."""

    def __init__(self, repositorio: RepositorioMemoria):
        self.repositorio = repositorio
        self._por_chave: dict[str, str] = {}

    def agendar(self, tipo: str, chave_idempotencia: str) -> Tarefa:
        existente_id = self._por_chave.get(chave_idempotencia)
        if existente_id:
            existente = self.repositorio.tarefas[existente_id]
            if existente.tipo != tipo:
                raise IdempotenciaViolada("Chave já usada por outro tipo de tarefa.")
            return existente
        tarefa = Tarefa(str(uuid4()), tipo, chave_idempotencia)
        self._por_chave[chave_idempotencia] = tarefa.identificador
        self.repositorio.tarefas[tarefa.identificador] = tarefa
        return tarefa

    def reivindicar(self, agora: datetime | None = None, minutos: int = 10) -> Tarefa | None:
        agora = agora or datetime.now(timezone.utc)
        for tarefa in self.repositorio.tarefas.values():
            lease_expirado = tarefa.lease_ate is None or tarefa.lease_ate <= agora
            if tarefa.situacao == "pendente" and lease_expirado:
                tarefa.situacao = "executando"
                tarefa.tentativas += 1
                tarefa.lease_ate = agora + timedelta(minutes=minutos)
                return tarefa
        return None

    def concluir(self, identificador: str) -> None:
        tarefa = self.repositorio.tarefas[identificador]
        tarefa.situacao = "concluida"
        tarefa.lease_ate = None

    def falhar(self, identificador: str, erro_sanitizado: str) -> None:
        tarefa = self.repositorio.tarefas[identificador]
        tarefa.situacao = "pendente"
        tarefa.lease_ate = None
        tarefa.erro_sanitizado = sanitizar_log(erro_sanitizado)
