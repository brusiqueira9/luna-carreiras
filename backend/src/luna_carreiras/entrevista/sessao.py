"""Sessão limitada, fila de áudio explícita e apenas uma geração por vez."""
import asyncio
import base64
import json
import time
import logging
from uuid import uuid4
from websockets.exceptions import ConnectionClosed, InvalidStatus

from . import provedor
from .fontes import carregar, resumo

_LOG = logging.getLogger(__name__)
PRAZO_RENOVACAO = 540  # Renova antes dos dez minutos permitidos pelo Transcribe.


class RenovacaoPlanejada(Exception):
    """Troca da conexão Assistente, sem encerrar a sessão do entrevistado."""


class SessaoEntrevista:
    def __init__(self, cliente):
        self.cliente = cliente
        self.id = str(uuid4())
        self.fontes = carregar()
        self.revisao = 0
        self.automatica = True
        self.contexto = ''
        self.pendente = ''
        self.historico = []
        self.acao = 'responder'
        self.ultima_alteracao = time.monotonic()
        self.audio = asyncio.Queue(maxsize=600)  # Até 60 s de PCM durante reconexões.
        self.quadro_pendente = None
        self.renovar = asyncio.Event()
        self.limite_renovacao = 0
        self.trecho_incompleto = False
        self.trecho_finalizado = asyncio.Event()
        self.mudou = asyncio.Event()
        self.trava = asyncio.Lock()
        self.mensagem_em = []
        self.ultimo_audio = 0
        self.total_bytes = 0
        self.transcricoes = 0
        self.renovacoes = 0
        self.fala_ativa = False
        self.pergunta_manual = False
        self.geracao = None
        self.cliente_assistente = None

    async def emitir(self, tipo, **dados):
        async with self.trava:
            await self.cliente.send_json(dict(tipo=tipo, sessao=self.id, revisao=self.revisao, **dados))

    def invalidar(self):
        self.revisao += 1
        self.ultima_alteracao = time.monotonic()
        if self.geracao and not self.geracao.done():
            self.geracao.cancel()

    async def receber(self):
        while True:
            mensagem = await self.cliente.receive()
            if mensagem['type'] == 'websocket.disconnect':
                return
            bruto = mensagem.get('bytes')
            if bruto is not None:
                if not 2 <= len(bruto) <= 6400 or len(bruto) % 2:
                    raise ValueError('Quadro PCM inválido. Retome a captura.')
                self.total_bytes += len(bruto)
                self.ultimo_audio = time.monotonic()
                if self.audio.full():
                    raise ValueError('Fila de áudio cheia; houve uma lacuna. Interrompa e retome.')
                self.audio.put_nowait(bruto)
                continue
            texto = mensagem.get('text', '')
            if len(texto) > 12000:
                raise ValueError('Mensagem excede o limite.')
            dados = json.loads(texto)
            agora = time.monotonic()
            self.mensagem_em = [t for t in self.mensagem_em if agora-t < 60]
            self.mensagem_em.append(agora)
            if len(self.mensagem_em) > 60:
                raise ValueError('Muitos comandos. Aguarde e retome a sessão.')
            tipo = dados.get('tipo')
            if tipo == 'pergunta':
                pergunta = str(dados.get('texto', '')).strip()
                if not 3 <= len(pergunta) <= 2400:
                    raise ValueError('Pergunta deve ter entre 3 e 2400 caracteres.')
                self.invalidar()
                self.pendente = pergunta
                self.pergunta_manual = True
                self.acao = dados.get('acao', 'responder')
                if self.acao not in {'responder', 'mais curta', 'aprofundar', 'dar um exemplo'}:
                    raise ValueError('Ação inválida.')
                self.mudou.set()
                await self.emitir('pergunta', texto=pergunta, manual=True)
            elif tipo == 'automatica':
                self.automatica = bool(dados.get('ativa'))
                self.invalidar()
                self.mudou.clear()
                self.pendente = ''
                await self.emitir('automatica', ativa=self.automatica)
            elif tipo == 'contexto':
                self.contexto = str(dados.get('texto', ''))[:3000]
                self.invalidar()
                self.mudou.clear()
                self.pendente = ''
                await self.emitir('contexto', texto='Contexto aplicado às próximas perguntas.')
            elif tipo == 'captura_trocada':
                self.invalidar()
                self.pendente = ''
                self.mudou.clear()
                await self.emitir('captura_trocada', texto='Nova aba conectada. Confira a continuidade do trecho na transcrição.')
            elif tipo == 'encerrar':
                return
            elif tipo == 'ping':
                await self.emitir('pong', bytes_pcm=self.total_bytes, transcricoes=self.transcricoes)
            else:
                raise ValueError('Comando de entrevista não permitido.')

    async def enviar_audio(self, socket):
        while True:
            if self.quadro_pendente is None:
                self.quadro_pendente = await self.audio.get()
            await socket.send(json.dumps({'realtimeInput': {'audio': {
                'data': base64.b64encode(self.quadro_pendente).decode(), 'mimeType': 'audio/pcm;rate=16000'}}}))
            self.quadro_pendente = None

    async def receber_transcricao(self, socket):
        async for mensagem in socket:
            dados = json.loads(mensagem)
            if dados.get('error'):
                codigo = dados['error'].get('code')
                raise RuntimeError('Cota Assistente atingida.' if codigo == 429 else 'Falha na transcrição Assistente.')
            if 'goAway' in dados:
                try:
                    restante = float(str(dados['goAway'].get('timeLeft', '5s')).removesuffix('s'))
                except (TypeError, ValueError):
                    restante = 5
                self.limite_renovacao = time.monotonic()+max(0, min(restante-2, 25))
                self.renovar.set()
                continue
            conteudo = dados.get('serverContent', {})
            if dados.get('voiceActivity', {}).get('type') == 'ACTIVITY_START':
                self.fala_ativa = True
                self.trecho_incompleto = True
                self.pergunta_manual = False
                self.invalidar()
                self.mudou.clear()
                await self.emitir('fala_iniciada')
            if dados.get('voiceActivity', {}).get('type') == 'ACTIVITY_END':
                self.fala_ativa = False
            parcial = conteudo.get('interimInputTranscription', {}).get('text')
            if parcial:
                self.trecho_incompleto = True
                self.invalidar()
                self.mudou.clear()
                await self.emitir('transcricao', texto=parcial, consolidada=False)
            final = conteudo.get('inputTranscription', {}).get('text')
            if final:
                self.trecho_incompleto = False
                self.trecho_finalizado.set()
                self.invalidar()
                self.transcricoes += 1
                self.pergunta_manual = False
                self.pendente = (self.pendente + ' ' + final).strip()[-6000:]
                self.acao = 'responder'
                await self.emitir('transcricao', texto=final, consolidada=True)
                if self.automatica:
                    self.mudou.set()
        raise ConnectionError('Transcrição desconectada.')

    async def aguardar_renovacao(self):
        try:
            await asyncio.wait_for(self.renovar.wait(), PRAZO_RENOVACAO)
        except TimeoutError:
            pass
        limite = self.limite_renovacao or time.monotonic()+25
        # Prefere uma pausa e a transcrição final, sem esperar até o corte obrigatório.
        while time.monotonic() < limite and (self.fala_ativa or self.trecho_incompleto
                or time.monotonic()-self.ultima_alteracao < .6):
            await asyncio.sleep(.1)
        raise RenovacaoPlanejada()

    async def transcrever(self):
        falhas = 0
        while True:
            inicio = time.monotonic()
            try:
                socket = await provedor.conectar()
                async with socket:
                    self.renovar.clear()
                    self.limite_renovacao = 0
                    await self.emitir('pronto', modelo_transcricao=provedor.MODELO_TRANSCRICAO,
                                      modelo_resposta=provedor.MODELO_RESPOSTA, fontes=resumo(self.fontes))
                    tarefas = [asyncio.create_task(self.enviar_audio(socket)),
                               asyncio.create_task(self.receber_transcricao(socket)),
                               asyncio.create_task(self.aguardar_renovacao())]
                    try:
                        feitas, _ = await asyncio.wait(tarefas, return_when=asyncio.FIRST_COMPLETED)
                        for feita in feitas:
                            feita.result()
                    except RenovacaoPlanejada:
                        # O PCM novo fica na fila enquanto o Assistente finaliza a fala antiga.
                        tarefas[0].cancel()
                        await asyncio.gather(tarefas[0], return_exceptions=True)
                        if self.trecho_incompleto:
                            self.trecho_finalizado.clear()
                            await socket.send(json.dumps({'realtimeInput': {'audioStreamEnd': True}}))
                            try:
                                await asyncio.wait_for(self.trecho_finalizado.wait(), 1.5)
                            except TimeoutError:
                                await self.emitir('erro_resposta', texto='A conexão está sendo renovada automaticamente. Se o último trecho ficou cortado, corrija a pergunta; as próximas respostas continuam ativas.')
                        raise
                    finally:
                        for tarefa in tarefas:
                            tarefa.cancel()
                        await asyncio.gather(*tarefas, return_exceptions=True)
            except RenovacaoPlanejada:
                falhas = 0
                self.renovacoes += 1
                self.fala_ativa = False
                self.trecho_incompleto = False
                await self.emitir('renovando', texto='Renovando a conexão automaticamente; captura e respostas preservadas.')
            except (ConnectionError, ConnectionClosed, InvalidStatus, OSError, TimeoutError) as erro:
                if isinstance(erro, InvalidStatus) and erro.response.status_code not in {408, 500, 502, 503, 504}:
                    raise provedor.FalhaAssistente('Assistente recusou a conexão. Verifique acesso ou cota.') from None
                falhas = 1 if time.monotonic()-inicio >= 30 else falhas+1
                self.renovacoes += 1
                _LOG.info('Entrevista: reconexao sessao=%s motivo=%s', self.id, type(erro).__name__)
                if self.trecho_incompleto:
                    await self.emitir('erro_resposta', texto='Reconectando automaticamente. O trecho em andamento pode precisar de correção; as próximas respostas continuam ativas.')
                self.fala_ativa = False
                self.trecho_incompleto = False
                await self.emitir('renovando', texto='Reconectando automaticamente; o áudio está sendo guardado para retomar.')
                await asyncio.sleep(min(2**min(falhas-1, 2), 4))

    async def responder(self):
        while True:
            await self.mudou.wait()
            # O prazo é no servidor: timers de aba oculta não governam a detecção.
            await asyncio.sleep(.05)
            espera = .05 if self.pergunta_manual else .45
            if (self.fala_ativa and not self.pergunta_manual) or time.monotonic()-self.ultima_alteracao < espera:
                continue
            self.mudou.clear()
            revisao, pergunta, acao = self.revisao, self.pendente, self.acao
            if not pergunta:
                continue
            await self.emitir('gerando', pergunta=pergunta)
            inicio = time.monotonic()
            try:
                self.geracao = asyncio.create_task(provedor.gerar(pergunta, self.fontes, self.contexto,
                    self.historico, acao, self.cliente_assistente))
                resultado = await self.geracao
                if self.revisao != revisao:
                    await self.emitir('descartada', revisao_descartada=revisao)
                    continue
                self.pendente = ''
                if resultado is None:
                    await self.emitir('sem_pergunta')
                    continue
                resultado.update(id=str(uuid4()), revisao_pergunta=revisao,
                                 fontes_versao=self.fontes['versao'],
                                 geracao_ms=round((time.monotonic()-inicio)*1000),
                                 apos_estabilizacao_ms=round((time.monotonic()-self.ultima_alteracao)*1000))
                self.historico.append(resultado)
                self.historico = self.historico[-80:]
                await self.emitir('resposta', **resultado)
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise
                await self.emitir('descartada', revisao_descartada=revisao)
            except (ValueError, RuntimeError, TimeoutError, OSError, KeyError) as erro:
                _LOG.warning('Entrevista: geracao recusada sessao=%s revisao=%d motivo=%s', self.id, revisao, type(erro).__name__)
                if self.revisao == revisao:
                    texto = str(erro) if isinstance(erro, provedor.FalhaAssistente) else 'Não foi possível obter uma resposta fundamentada. Corrija a pergunta e tente novamente; a captura continua.'
                    await self.emitir('erro_resposta', texto=texto)
            finally:
                self.geracao = None

    async def acompanhar(self):
        while True:
            await asyncio.sleep(10)
            await self.emitir('telemetria', bytes_pcm=self.total_bytes, transcricoes=self.transcricoes,
                              fila=self.audio.qsize(), renovacoes=self.renovacoes)
            if self.ultimo_audio and time.monotonic()-self.ultimo_audio > 12:
                raise RuntimeError('Áudio deixou de chegar. Interrompa e retome a captura.')

    async def executar(self):
        async with provedor.criar_cliente() as cliente:
            self.cliente_assistente = cliente
            await self._executar_tarefas()

    async def _executar_tarefas(self):
        tarefas = [asyncio.create_task(f()) for f in
                   (self.receber, self.transcrever, self.responder, self.acompanhar)]
        try:
            feitas, _ = await asyncio.wait(tarefas, return_when=asyncio.FIRST_COMPLETED)
            for feita in feitas:
                feita.result()
        finally:
            for tarefa in tarefas:
                tarefa.cancel()
            await asyncio.gather(*tarefas, return_exceptions=True)
