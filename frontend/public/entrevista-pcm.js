// Processa somente a faixa de áudio selecionada. A saída permanece silenciosa.
class ConversorEntrevista extends AudioWorkletProcessor {
  constructor() {
    super();
    this.acumulado = 0;
    this.soma = 0;
    this.quantidade = 0;
    this.bloco = new Int16Array(1600);
    this.indice = 0;
    this.pico = 0;
  }
  process(entradas) {
    const canais = entradas[0];
    if (!canais?.[0]) return true;
    for (let i = 0; i < canais[0].length; i++) {
      let amostra = 0;
      for (const canal of canais) amostra += canal[i] / canais.length;
      this.soma += amostra;
      this.quantidade++;
      this.acumulado += 16000;
      if (this.acumulado >= sampleRate) {
        const valor = Math.max(-1, Math.min(1, this.soma / this.quantidade));
        this.bloco[this.indice++] = valor < 0 ? valor * 32768 : valor * 32767;
        this.pico = Math.max(this.pico, Math.abs(valor));
        this.soma = 0; this.quantidade = 0; this.acumulado -= sampleRate;
        if (this.indice === 1600) {
          this.port.postMessage({pcm: this.bloco.buffer, pico: this.pico}, [this.bloco.buffer]);
          this.bloco = new Int16Array(1600); this.indice = 0; this.pico = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor('conversor-entrevista', ConversorEntrevista);
