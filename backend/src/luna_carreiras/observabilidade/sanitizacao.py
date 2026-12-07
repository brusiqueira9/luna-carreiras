from __future__ import annotations

import re


_PADRAO_SENSIVEL = re.compile(
    r"(?i)(token|secret|password|senha|cookie|authorization|client_secret)\s*[:=]\s*[^,;\s]+"
)


def sanitizar_log(mensagem: str) -> str:
    return _PADRAO_SENSIVEL.sub(r"\1=[omitido]", mensagem)[:2000]
