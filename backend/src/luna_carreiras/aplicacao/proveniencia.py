from __future__ import annotations

from dataclasses import dataclass

from luna_carreiras.adaptadores.persistencia import RepositorioMemoria
from luna_carreiras.dominio.modelos import ItemFonte, RegistroOrigem


@dataclass(frozen=True, slots=True)
class ResultadoProveniencia:
    situacao: str
    origem: RegistroOrigem


class ReconciliadorProveniencia:
    """Módulo profundo para detectar mudanças sem apagar histórico."""

    def __init__(self, repositorio: RepositorioMemoria):
        self.repositorio = repositorio

    def aplicar(self, item: ItemFonte) -> ResultadoProveniencia:
        chave = item.chave_origem
        anterior = self.repositorio.origens.get(chave)
        situacao = "novo"
        if anterior is not None:
            if anterior.caminho != item.caminho and anterior.hash_conteudo == item.hash_conteudo:
                situacao = "renomeado"
            elif anterior.hash_conteudo == item.hash_conteudo and anterior.versao == item.versao:
                situacao = "inalterado"
            else:
                situacao = "atualizado"
        origem = RegistroOrigem(
            fonte=item.fonte,
            identificador=item.identificador,
            versao=item.versao,
            hash_conteudo=item.hash_conteudo,
            caminho=item.caminho,
            situacao="atual",
            observado_em=item.observado_em,
        )
        self.repositorio.registrar_origem(origem)
        return ResultadoProveniencia(situacao=situacao, origem=origem)

    def marcar_ausentes(
        self, fonte: str, identificadores_observados: set[str]
    ) -> tuple[RegistroOrigem, ...]:
        removidos: list[RegistroOrigem] = []
        for chave, anterior in tuple(self.repositorio.origens.items()):
            if chave[0] != fonte or chave[1] in identificadores_observados:
                continue
            removido = RegistroOrigem(
                fonte=anterior.fonte,
                identificador=anterior.identificador,
                versao=anterior.versao,
                hash_conteudo=anterior.hash_conteudo,
                caminho=anterior.caminho,
                situacao="ausente_na_fonte",
                observado_em=anterior.observado_em,
            )
            self.repositorio.registrar_origem(removido)
            removidos.append(removido)
        return tuple(removidos)
