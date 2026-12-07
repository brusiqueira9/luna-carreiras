from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any

from luna_carreiras.dominio.erros import ErroLuna, FonteNaoConfigurada
from luna_carreiras.dominio.modelos import ItemFonte


@dataclass(frozen=True, slots=True)
class ComandosRcloneSomenteLeitura:
    """Gera comandos rclone de leitura sem executá-los."""

    remoto: str
    raiz: str

    def listar_json(self) -> tuple[str, ...]:
        return (
            "rclone",
            "lsjson",
            "--recursive",
            "--hash",
            "--metadata",
            f"{self.remoto}:{self.raiz}",
        )

    def baixar(self, caminho_remoto: str, destino: str) -> tuple[str, ...]:
        origem = PurePosixPath(self.raiz) / caminho_remoto
        return ("rclone", "copyto", f"{self.remoto}:{origem}", destino)

    def ler(self, caminho_remoto: str) -> tuple[str, ...]:
        origem = PurePosixPath(self.raiz) / caminho_remoto
        return ("rclone", "cat", f"{self.remoto}:{origem}")


class AdaptadorCerebroRclone:
    """Seam futura do Drive; não lê configuração nem executa comandos no T1."""

    nome = "cerebro-drive"

    def __init__(self, comandos: ComandosRcloneSomenteLeitura | None = None):
        self.comandos = comandos

    def listar(self, cursor: str | None = None):
        del cursor
        if self.comandos is None:
            raise FonteNaoConfigurada(
                "O rclone/OAuth do Cérebro ainda não foi configurado."
            )
        return self.comandos.listar_json()

    def escrever(self, *_args: object, **_kwargs: object) -> None:
        from luna_carreiras.adaptadores.fontes import negar_escrita_externa

        negar_escrita_externa(self.nome, "escrita")


class ClienteCerebroRclone:
    """Cliente real de leitura; nenhum subcomando rclone altera o Drive."""

    nome = "cerebro-drive"
    extensoes_permitidas = frozenset({".md", ".markdown", ".txt", ".html"})
    caminhos_amostra = (
        "Projetos/Luna Carreiras/README.md",
        "Projetos/Luna Carreiras/01-VISAO-GERAL.md",
        "Projetos/Luna Carreiras/02-ARQUITETURA.md",
        "Projetos/Luna Carreiras/03-REQUISITOS.md",
        "Projetos/Luna Carreiras/04-PLANO-DE-ENTREGAS.md",
        "Projetos/Luna Carreiras/05-INSTRUCOES-AGENTES.md",
        "Administração/Registros/DEC-019 - prioridade a contratação verificável e canais diretos.md",
        "Áreas/Carreira/Candidaturas/relatorio-completo-de-candidaturas.html",
        "Áreas/Carreira/Bases de currículo.md",
        "Áreas/Carreira/Competências e habilidades profissionais.md",
        "Áreas/Carreira/Formação acadêmica de Ana Costa.md",
        "Áreas/Carreira/Experiência profissional na AgroCP.md",
        "Áreas/Carreira/Experiência profissional autônoma em TI.md",
        "Áreas/Carreira/Protocolo de candidatura.md",
        "Áreas/Carreira/2026-10-28-Aprendizados-Entrevista-RH-Imperio.md",
        "Recursos/Oficiais/Curriculo_Usuário_Siqueira_Design_Original.html",
    )

    def __init__(
        self, remoto: str, raiz: str, config: str | None = None,
        executavel: str = "rclone", *, pasta_id: str = "", limite_itens: int = 20,
        caminhos_permitidos: tuple[str, ...] | None = None,
    ):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", remoto) or raiz != "luna-knowledge-base":
            raise FonteNaoConfigurada("Remote ou raiz do Cérebro inválidos.")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", pasta_id):
            raise FonteNaoConfigurada("Identificador confirmado da pasta do Cérebro é obrigatório.")
        if not 1 <= limite_itens <= 20:
            raise FonteNaoConfigurada("O lote controlado deve conter de 1 a 20 documentos.")
        caminhos = self.caminhos_amostra if caminhos_permitidos is None else caminhos_permitidos
        if not caminhos or len(caminhos) > 20:
            raise FonteNaoConfigurada("A amostra deve declarar no máximo 20 caminhos.")
        for caminho in caminhos:
            self._validar_caminho(caminho)
        self.remoto = remoto
        self.raiz = raiz
        self.config = config
        self.executavel = executavel
        self.pasta_id = pasta_id
        self.identificador_fonte = f"{remoto}:pasta={pasta_id}:amostra-v1"
        self.limite_itens = limite_itens
        self.caminhos_permitidos = frozenset(caminhos)

    @staticmethod
    def _validar_caminho(caminho: str) -> None:
        if (
            not caminho or PurePosixPath(caminho).is_absolute()
            or any(parte in {"", ".", ".."} for parte in caminho.split("/"))
            or any(caractere in caminho for caractere in ("\\", ":", "\x00", "\n", "\r", "*", "?", "[", "]", "{", "}"))
        ):
            raise FonteNaoConfigurada("Caminho do Cérebro fora dos limites permitidos.")

    def _comando(self, *argumentos: str) -> list[str]:
        comando = [self.executavel]
        if self.config:
            comando.extend(["--config", self.config])
        comando.extend([
            "--drive-root-folder-id", self.pasta_id, "--drive-skip-shortcuts",
            "--timeout", "20s", "--contimeout", "10s", "--retries", "1",
            "--low-level-retries", "1", "--tpslimit", "2",
        ])
        comando.extend(argumentos)
        return comando

    def _executar(self, *argumentos: str, texto: bool = False) -> Any:
        try:
            return subprocess.run(
                self._comando(*argumentos), check=True, capture_output=True,
                text=texto, timeout=120,
            ).stdout
        except subprocess.CalledProcessError as erro:
            detalhe = str(erro.stderr or "")
            if "rateLimitExceeded" in detalhe or "RATE_LIMIT_EXCEEDED" in detalhe:
                raise ErroLuna("Leitura do Drive bloqueada por cota do projeto OAuth.") from None
            raise ErroLuna("Falha de leitura do Drive; checkpoint anterior preservado.") from None
        except (subprocess.TimeoutExpired, OSError):
            raise ErroLuna("Drive indisponível; checkpoint anterior preservado.") from None

    def listar_itens(self, cursor: str | None = None, limite_bytes: int = 2_000_000) -> tuple[tuple[ItemFonte, ...], str | None]:
        # O caminho remoto é relativo ao ID fixado, nunca à raiz de Meu Drive.
        filtros = tuple(
            argumento for caminho in sorted(self.caminhos_permitidos)
            for argumento in ("--include", f"/{caminho}")
        )
        resultado = self._executar(
            "lsjson", "--recursive", "--hash", "--files-only", *filtros,
            f"{self.remoto}:", texto=True,
        )
        try:
            checkpoint = json.loads(cursor) if cursor else {"versao": 1, "arquivos": {}}
            if checkpoint["versao"] != 1 or not isinstance(checkpoint["arquivos"], dict):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise ErroLuna("Checkpoint Drive incompatível; revisão necessária antes da retomada.") from None
        entradas: list[ItemFonte] = []
        for registro in sorted(json.loads(resultado or "[]"), key=lambda valor: str(valor.get("Path", ""))):
            caminho = str(registro.get("Path", ""))
            self._validar_caminho(caminho)
            if caminho not in self.caminhos_permitidos:
                continue
            extensao = PurePosixPath(caminho).suffix.casefold()
            if extensao not in self.extensoes_permitidas:
                continue
            modificado = str(registro.get("ModTime", ""))
            tamanho = int(registro.get("Size", 0) or 0)
            hashes = registro.get("Hashes") or {}
            versao = str(hashes.get("md5") or hashes.get("sha1") or modificado or tamanho)
            identificador = str(registro.get("ID") or "")
            if not identificador:
                raise ErroLuna("Documento do Drive sem identificador de proveniência.")
            estado = {"versao": versao, "caminho": caminho}
            if checkpoint["arquivos"].get(identificador) == estado:
                continue
            if tamanho > limite_bytes:
                raise ErroLuna("Documento da amostra excede o limite; checkpoint preservado.")
            bruto = self._executar("cat", "--head", str(limite_bytes + 1), f"{self.remoto}:{caminho}")
            if len(bruto) > limite_bytes:
                raise ErroLuna("Documento da amostra excede o limite; checkpoint preservado.")
            try:
                conteudo = bruto.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                raise ErroLuna("Documento da amostra não é UTF-8 válido; checkpoint preservado.") from None
            observado = _parse_datahora(modificado)
            entradas.append(
                ItemFonte(
                    fonte=self.nome,
                    identificador=identificador,
                    versao=versao,
                    titulo=str(registro.get("Name") or PurePosixPath(caminho).name),
                    conteudo=conteudo,
                    caminho=caminho,
                    observado_em=observado,
                )
            )
            checkpoint["arquivos"][identificador] = estado
            if len(entradas) >= self.limite_itens:
                break
        return tuple(entradas), json.dumps(checkpoint, ensure_ascii=False, sort_keys=True)


def cliente_cerebro_do_ambiente() -> ClienteCerebroRclone:
    return ClienteCerebroRclone(
        remoto=os.getenv("LUNA_DRIVE_REMOTO", ""),
        raiz=os.getenv("LUNA_DRIVE_RAIZ", ""),
        config=os.getenv("LUNA_DRIVE_RCLONE_CONFIG") or None,
        pasta_id=os.getenv("LUNA_DRIVE_PASTA_ID", ""),
        limite_itens=int(os.getenv("LUNA_DRIVE_LIMITE_DOCUMENTOS", "20")),
    )


def _parse_datahora(valor: str) -> datetime:
    if not valor:
        return datetime.now(timezone.utc)
    resultado = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    return resultado if resultado.tzinfo else resultado.replace(tzinfo=timezone.utc)
