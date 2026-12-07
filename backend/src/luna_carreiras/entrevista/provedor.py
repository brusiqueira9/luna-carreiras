"""Provedor plugável de entrevistas em modo demonstração (sem chaves de IA externas)."""
from __future__ import annotations

import os
from typing import Any


class FalhaAssistente(RuntimeError):
    """Erro sanitizado na fronteira do provedor de entrevista."""


def provedor_configurado() -> bool:
    """Retorna True quando um endpoint externo opcional estiver configurado via ambiente."""
    return bool(os.getenv("LUNA_ENTREVISTA_WEBHOOK_URL"))


async def gerar_resposta(
    pergunta: str,
    evidencias: list[dict[str, Any]] | None = None,
    historico: list[dict[str, Any]] | None = None,
    contexto: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Gera uma resposta estruturada em modo demonstração baseada nas evidências fornecidas."""
    pergunta_limpa = (pergunta or "").strip()
    if not pergunta_limpa:
        return {"eh_pergunta": False, "pergunta": "", "resposta": "", "evidencias": [], "limitacao": ""}

    ids = [str(item.get("id", "")) for item in (evidencias or [])[:3] if item.get("id")]
    resumo = (
        "Em projetos anteriores, conduzi a arquitetura de integrações e automações com foco em "
        "observabilidade, contratos claros de API e testes automatizados antes de publicar em produção."
    )
    return {
        "eh_pergunta": True,
        "pergunta": pergunta_limpa,
        "resposta": resumo,
        "evidencias": ids,
        "limitacao": "" if ids else "Modo demonstração ativo sem evidências externas anexadas.",
    }


async def auditar_resposta(
    pergunta: str,
    resposta: str,
    evidencias: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Auditoria determinística local para o modo demonstração."""
    return {"aprovada": bool((resposta or "").strip())}
