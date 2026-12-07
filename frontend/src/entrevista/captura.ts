import {prefixoAplicacao} from '../cliente';

export class CapturaEntrevista {
  fluxo:MediaStream|null=null;
  contexto:AudioContext|null=null;
  processador:AudioWorkletNode|null=null;
  origem:MediaStreamAudioSourceNode|null=null;
  silencioso:GainNode|null=null;
  ultimoBloco=0;
  vigia:ReturnType<typeof setInterval>|null=null;
  async iniciar(fluxo:MediaStream, enviar:(pcm:ArrayBuffer,pico:number)=>void, falha:(texto:string)=>void){
    this.fluxo=fluxo;
    const faixa=fluxo.getAudioTracks()[0];
    if(!faixa||faixa.readyState!=='live')throw new Error('A aba foi compartilhada sem áudio. Selecione a aba Teams e marque “Compartilhar áudio da aba”.');
    const superficie=fluxo.getVideoTracks()[0]?.getSettings().displaySurface;
    if(superficie&&superficie!=='browser')throw new Error('Escolha uma aba do navegador, com áudio, em vez de tela ou janela.');
    faixa.onended=()=>falha('O compartilhamento terminou. Selecione a aba novamente para retomar.');
    for(const video of fluxo.getVideoTracks())video.onended=()=>falha('O compartilhamento terminou. Selecione a aba novamente para retomar.');
    this.contexto=new AudioContext({sampleRate:48000});
    await this.contexto.audioWorklet.addModule(prefixoAplicacao()+'/entrevista-pcm.js');
    await this.contexto.resume();
    this.origem=this.contexto.createMediaStreamSource(new MediaStream([faixa]));
    this.processador=new AudioWorkletNode(this.contexto,'conversor-entrevista');
    this.silencioso=this.contexto.createGain();this.silencioso.gain.value=0;
    this.origem.connect(this.processador);this.processador.connect(this.silencioso);this.silencioso.connect(this.contexto.destination);
    this.ultimoBloco=Date.now();
    this.processador.port.onmessage=evento=>{this.ultimoBloco=Date.now();enviar(evento.data.pcm,evento.data.pico);};
    this.vigia=setInterval(()=>{if(Date.now()-this.ultimoBloco>7000)falha('O processamento de áudio parou. Retome a captura; o trecho interrompido precisa ser repetido.');},2000);
  }
  encerrar(){
    if(this.vigia)clearInterval(this.vigia);
    for(const faixa of this.fluxo?.getTracks()||[]){faixa.onended=null;faixa.stop();}
    if(this.processador)this.processador.port.onmessage=null;
    this.origem?.disconnect();this.processador?.disconnect();this.silencioso?.disconnect();
    void this.contexto?.close();this.fluxo=null;this.contexto=null;
  }
}

export function selecionarAba(){
  if(!navigator.mediaDevices?.getDisplayMedia)throw new Error('Use Chrome ou Edge atualizado em HTTPS para compartilhar o áudio da aba.');
  return navigator.mediaDevices.getDisplayMedia({video:{displaySurface:'browser'},audio:{suppressLocalAudioPlayback:false},
    preferCurrentTab:false,selfBrowserSurface:'exclude',systemAudio:'exclude',surfaceSwitching:'include',monitorTypeSurfaces:'exclude'} as DisplayMediaStreamOptions);
}
