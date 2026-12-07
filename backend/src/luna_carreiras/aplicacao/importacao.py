from __future__ import annotations

from dataclasses import dataclass

from luna_carreiras.adaptadores.persistencia import RepositorioMemoria
from luna_carreiras.aplicacao.proveniencia import ReconciliadorProveniencia
from luna_carreiras.dominio.modelos import (
    DocumentoCerebro,
    ItemFonte,
    Mensagem,
    Pendencia,
)


@dataclass(frozen=True, slots=True)
class ResultadoLote:
    fonte: str
    total: int
    novos: int
    atualizados: int
    inalterados: int
    pendencias: int


class OrquestradorImportacao:
    """Importa fontes, preserva proveniência e reduz dados não relevantes."""

    def __init__(self, repositorio: RepositorioMemoria):
        self.repositorio = repositorio
        self.proveniencia = ReconciliadorProveniencia(repositorio)

    def importar(self, itens: tuple[ItemFonte, ...]) -> ResultadoLote:
        contadores = {"novo": 0, "atualizado": 0, "inalterado": 0, "renomeado": 0}
        pendencias = 0
        vistos: set[str] = set()
        fonte = itens[0].fonte if itens else "desconhecida"

        for item in itens:
            vistos.add(item.identificador)
            resultado = self.proveniencia.aplicar(item)
            contadores[resultado.situacao] = contadores.get(resultado.situacao, 0) + 1
            if item.fonte == "cerebro-drive":
                self.repositorio.substituir_documento(
                    DocumentoCerebro(resultado.origem, item.titulo, item.conteudo)
                )
            elif item.fonte == "zoho-mail":
                mensagem, pendente = self._mensagem(item, resultado.origem)
                self.repositorio.adicionar_mensagem(mensagem)
                if pendente:
                    self.repositorio.adicionar_pendencia(pendente)
                    pendencias += 1

        self.proveniencia.marcar_ausentes(fonte, vistos)
        self.repositorio.registrar_auditoria(
            "lote_importacao",
            f"fonte={fonte};total={len(itens)};pendencias={pendencias}",
        )
        return ResultadoLote(
            fonte=fonte,
            total=len(itens),
            novos=contadores.get("novo", 0),
            atualizados=contadores.get("atualizado", 0) + contadores.get("renomeado", 0),
            inalterados=contadores.get("inalterado", 0),
            pendencias=pendencias,
        )

    def _mensagem(self, item: ItemFonte, origem) -> tuple[Mensagem, Pendencia | None]:
        relevancia = item.metadados.get("relevancia", "ambigua")
        if relevancia == "nao_relevante":
            return (
                Mensagem(
                    origem=origem,
                    assunto=item.titulo,
                    remetente=str(item.metadados.get("remetente", "")),
                    conteudo=None,
                    situacao="descartada",
                ),
                None,
            )
        pendencia = None
        situacao = "relevante"
        conteudo = item.conteudo
        if relevancia != "relevante":
            situacao = "ambigua"
            pendencia = Pendencia(
                tipo="associacao_mensagem",
                descricao="Mensagem requer revisão humana antes da consolidação.",
                origem=(origem.fonte, origem.identificador),
            )
        return (
            Mensagem(
                origem=origem,
                assunto=item.titulo,
                remetente=str(item.metadados.get("remetente", "")),
                conteudo=conteudo,
                situacao=situacao,
            ),
            pendencia,
        )
