from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from luna_carreiras.entrada.api import AplicacaoHttp, Requisicao, VerificadorHmac


class ManipuladorHttp(BaseHTTPRequestHandler):
    aplicacao = AplicacaoHttp()
    verificador = None

    def do_GET(self) -> None:  # noqa: N802 - contrato da biblioteca padrão
        requisicao = Requisicao("GET", self.path, cabecalhos=dict(self.headers.items()))
        self._responder(self.aplicacao.atender(requisicao, self.verificador))

    def do_POST(self) -> None:  # noqa: N802 - contrato da biblioteca padrão
        tamanho = int(self.headers.get("Content-Length", "0"))
        corpo = self.rfile.read(tamanho)
        requisicao = Requisicao(
            "POST", self.path, corpo=corpo, cabecalhos=dict(self.headers.items())
        )
        self._responder(self.aplicacao.atender(requisicao, self.verificador))

    def _responder(self, resposta) -> None:
        corpo = json.dumps(resposta.corpo, default=str).encode("utf-8")
        self.send_response(resposta.status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


def criar_servidor(endereco: tuple[str, int] = ("127.0.0.1", 8000)) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(endereco, ManipuladorHttp)


if __name__ == "__main__":
    criar_servidor().serve_forever()
