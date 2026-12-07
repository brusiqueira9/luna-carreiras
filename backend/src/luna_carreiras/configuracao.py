from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConfiguracaoAplicacao:
    ambiente: str = "desenvolvimento"
    banco_host: str = "postgres"
    banco_nome: str = "luna_carreiras"
    janela_inicio: int = 14
    janela_fim: int = 23

    @classmethod
    def de_ambiente(cls) -> "ConfiguracaoAplicacao":
        return cls(
            ambiente=os.getenv("LUNA_AMBIENTE", "desenvolvimento"),
            banco_host=os.getenv("LUNA_BANCO_HOST", "postgres"),
            banco_nome=os.getenv("LUNA_BANCO_NOME", "luna_carreiras"),
        )
