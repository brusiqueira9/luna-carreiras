class ErroLuna(Exception):
    """Erro base com mensagem segura para o usuário."""


class OperacaoExternaBloqueada(ErroLuna):
    """Indica uma operação proibida sobre uma fonte externa."""


class FonteNaoConfigurada(ErroLuna):
    """Indica que uma fonte ainda não recebeu configuração autorizada."""


class IdempotenciaViolada(ErroLuna):
    """Indica tentativa de repetir uma tarefa com chave incompatível."""


class EstadoInseguro(ErroLuna):
    """Indica resultado externo incerto que não pode ser repetido às cegas."""
