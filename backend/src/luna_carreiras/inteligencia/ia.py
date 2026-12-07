"""Adaptador plugável de análise de vagas e preparação (modo demonstração sem chaves de IA)."""
from __future__ import annotations

import os
from typing import Any


class ErroAnalise(RuntimeError):
    """Erro sanitizado na camada de análise de candidaturas."""


def configuracao_ativa() -> dict[str, Any]:
    """Informa o modo atual do adaptador de análise."""
    webhook = os.getenv("LUNA_ANALISE_WEBHOOK_URL", "").strip()
    return {
        "modo": "webhook" if webhook else "demo",
        "configurado": bool(webhook),
    }


def analisar_vaga_demo(titulo: str, empresa: str, descricao: str = "") -> dict[str, Any]:
    """Retorna uma análise determinística para demonstração local do painel."""
    return {
        "titulo": titulo,
        "empresa": empresa,
        "aderencia_estimada": 86,
        "pontos_fortes": [
            "Experiência em arquitetura web moderna (React, TypeScript, Python)",
            "Prática com automação, observabilidade e entregas iterativas",
        ],
        "lacunas": [
            "Validar requisitos específicos de infraestrutura na etapa técnica",
        ],
        "perguntas_sugeridas": [
            "Como o time mede qualidade e confiabilidade nas entregas?",
            "Quais são os principais desafios técnicos nos próximos 6 meses?",
        ],
    }
