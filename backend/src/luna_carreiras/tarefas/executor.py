from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from luna_carreiras.adaptadores.cerebro import cliente_cerebro_do_ambiente
from luna_carreiras.adaptadores.postgres import RepositorioPostgres
from luna_carreiras.adaptadores.zoho import ClienteZohoExistente
from luna_carreiras.dominio.erros import FonteNaoConfigurada


async def agendar_sincronizacao(
    repositorio: RepositorioPostgres, *, agora: datetime | None = None, inicio: bool = False
) -> bool:
    drive = bool(os.getenv("LUNA_DRIVE_REMOTO") and os.getenv("LUNA_DRIVE_RAIZ"))
    if not drive and not os.getenv("LUNA_ZOHO_CLIENT_PATH"):
        return False
    local = (agora or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Sao_Paulo"))
    if not inicio and not 14 <= local.hour < 23:
        return False
    janela = local.replace(minute=(local.minute // 30) * 30, second=0, microsecond=0)
    tipo=os.getenv('LUNA_EXECUTOR_TIPO','sincronizar')
    prefixo='luna-zoho-' if tipo=='sincronizar_zoho' else 'luna-sync-'
    await repositorio.agendar_tarefa(tipo, prefixo + janela.strftime("%Y-%m-%d-%H-%M"))
    return True


async def _manter_lease(repositorio: RepositorioPostgres, tarefa: dict) -> None:
    while True:
        await asyncio.sleep(60)
        if not await repositorio.renovar_tarefa(tarefa["id"], tarefa["tentativas"]):
            raise RuntimeError("lease_perdido")


async def sincronizar_fontes(repositorio: RepositorioPostgres) -> int:
    """Executa somente as fontes explicitamente configuradas para leitura."""
    importados = 0
    remoto = os.getenv("LUNA_DRIVE_REMOTO", "").strip()
    raiz = os.getenv("LUNA_DRIVE_RAIZ", "").strip()
    if bool(remoto) != bool(raiz):
        raise FonteNaoConfigurada(
            "Configuração Drive incompleta: remoto e raiz devem ser informados juntos."
        )
    if remoto and raiz:
        cliente = cliente_cerebro_do_ambiente()
        identificador = cliente.identificador_fonte
        cursor = await repositorio.cursor_fonte(cliente.nome, identificador)
        try:
            itens, novo_cursor = await asyncio.to_thread(cliente.listar_itens, cursor)
        except Exception as erro:
            await repositorio.registrar_fonte_falha(cliente.nome,identificador,type(erro).__name__)
            raise
        await repositorio.importar_itens(
            cliente.nome, identificador, itens, cursor=novo_cursor
        )
        importados += len(itens)
        await repositorio.registrar_fonte_recuperada(cliente.nome)

    caminho_zoho = os.getenv("LUNA_ZOHO_CLIENT_PATH", "").strip()
    if caminho_zoho:
        cliente = ClienteZohoExistente(Path(caminho_zoho))
        identificador = "zoho-mailbox"
        cursor = await repositorio.cursor_fonte(cliente.nome, identificador)
        try:
            itens, novo_cursor = await asyncio.to_thread(cliente.listar_itens, cursor)
        except Exception as erro:
            await repositorio.registrar_fonte_falha(cliente.nome,identificador,type(erro).__name__)
            raise
        await repositorio.importar_itens(
            cliente.nome, identificador, itens, cursor=novo_cursor
        )
        importados += len(itens)
        await repositorio.registrar_fonte_recuperada(cliente.nome)

    if not remoto and not raiz and not caminho_zoho:
        raise FonteNaoConfigurada(
            "Nenhuma fonte externa somente leitura está configurada para o executor."
        )
    return importados


async def executar_ciclo(repositorio: RepositorioPostgres) -> str:
    tarefa = await repositorio.reivindicar_tarefa(tipo=os.getenv('LUNA_EXECUTOR_TIPO','sincronizar'))
    if tarefa is None:
        return "sem_tarefa"
    batimento = asyncio.create_task(_manter_lease(repositorio, tarefa))
    trabalho = None
    try:
        tipo = tarefa["tipo"]
        if tipo in {"sincronizar","sincronizar_zoho"}:
            trabalho = asyncio.create_task(sincronizar_fontes(repositorio))
            terminadas, _ = await asyncio.wait((trabalho, batimento), return_when=asyncio.FIRST_COMPLETED)
            if batimento in terminadas:
                await batimento  # Interrompe se não puder renovar a concessão.
            await trabalho
            confirmada = await repositorio.concluir_tarefa(tarefa["id"], tarefa["tentativas"])
            return "concluida" if confirmada else "lease_perdido"
        raise ValueError(f"tipo de tarefa não implementado: {tipo}")
    except Exception as erro:
        await repositorio.falhar_tarefa(tarefa["id"], type(erro).__name__, tarefa["tentativas"])
        return "falha"
    finally:
        for processo in (trabalho, batimento):
            if processo is not None:
                processo.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await processo


async def ciclo_principal() -> None:
    repositorio = await RepositorioPostgres.criar_de_ambiente()
    intervalo = float(os.getenv("LUNA_EXECUTOR_INTERVALO", "30"))
    if intervalo < 1:
        raise ValueError("intervalo do executor deve ser de pelo menos um segundo")
    inicio = True
    conhecimento = None
    if os.getenv('LUNA_ENTREVISTA_BASE'):
        from luna_carreiras.entrevista.sincronizacao import acompanhar
        conhecimento = asyncio.create_task(acompanhar())
    try:
        while True:
            try:
                await agendar_sincronizacao(repositorio, inicio=inicio)
                inicio = False
                await executar_ciclo(repositorio)
                await repositorio.processar_lembretes()
            except Exception as erro:
                # Não registrar mensagens de drivers/HTTP que possam conter dados privados.
                print(f"executor_indisponivel:{type(erro).__name__}", flush=True)
            await asyncio.sleep(intervalo)
    finally:
        if conhecimento:
            conhecimento.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await conhecimento
        await repositorio.fechar()


if __name__ == "__main__":
    asyncio.run(ciclo_principal())
