import {useEffect,useRef,useState} from 'react';
import {prefixoAplicacao} from '../cliente';
import {CapturaEntrevista,selecionarAba} from './captura';
import type {EventoEntrevista,FontesEntrevista,RespostaEntrevista} from './tipos';

const CHAVE='luna-carreiras.entrevista.historico.v2';
export function usarEntrevista(){
  const [fontes,definirFontes]=useState<FontesEntrevista|null>(null),[erro,definirErro]=useState('');
  const [conexao,definirConexao]=useState('Pronta para iniciar'),[capturando,definirCapturando]=useState(false);
  const [iniciando,definirIniciando]=useState(false),[conectada,definirConectada]=useState(false),[sinal,definirSinal]=useState(0),[ultimoSinal,definirUltimoSinal]=useState(0);
  const [parcial,definirParcial]=useState(''),[transcricao,definirTranscricao]=useState<string[]>([]);
  const [historico,definirHistorico]=useState<RespostaEntrevista[]>(()=>{try{return JSON.parse(sessionStorage.getItem(CHAVE)||'[]');}catch{return [];}});
  const [selecionada,definirSelecionada]=useState<string|null>(null),[automatica,definirAutomatica]=useState(true);
  const [pergunta,definirPergunta]=useState(''),[gerando,definirGerando]=useState(false),[contexto,definirContexto]=useState('');
  const [atualizandoFontes,definirAtualizandoFontes]=useState(false);
  const [recebidos,definirRecebidos]=useState(0);
  const socket=useRef<WebSocket|null>(null),captura=useRef<CapturaEntrevista|null>(null),revisao=useRef(0),sessao=useRef('');
  const pronta=useRef<Promise<void>|null>(null),montado=useRef(true),momentoSinal=useRef(0);
  const ciclo=useRef(0);
  const alterandoFontes=useRef(false);
  const prefixo=prefixoAplicacao();
  async function carregarFontes(){
    const r=await fetch(prefixo+'/api/entrevista/fontes',{cache:'no-store'});const d=await r.json();
    if(!r.ok)throw new Error(d.erro||'Não foi possível carregar as fontes.');
    if(montado.current)definirFontes(d);
    return d as FontesEntrevista;
  }
  function parar(texto='Captura interrompida. Você pode selecionar a aba para retomar.'){
    ciclo.current++;
    captura.current?.encerrar();captura.current=null;
    socket.current?.close();socket.current=null;pronta.current=null;sessao.current='';
    if(montado.current){definirCapturando(false);definirConectada(false);definirIniciando(false);definirGerando(false);definirSinal(0);definirConexao(texto);}
  }
  function falhar(texto:string){parar('Interrompida — retome a captura');if(montado.current)definirErro(texto);}
  function conferirCiclo(marco:number){if(!montado.current||ciclo.current!==marco)throw new DOMException('Sessão encerrada.','AbortError');}
  function enviar(dados:object){if(socket.current?.readyState!==WebSocket.OPEN)throw new Error('Conexão indisponível. Retome a sessão.');socket.current.send(JSON.stringify(dados));}
  async function conectar(){
    if(pronta.current)return pronta.current;
    const marco=ciclo.current;
    definirConexao('Conectando ao Assistente…');
    const tarefa=(async()=>{
      const r=await fetch(prefixo+'/api/sessao',{cache:'no-store'});
      conferirCiclo(marco);
      if(!r.ok)throw new Error('Não foi possível autenticar a sessão.');
      const {csrf}=await r.json();
      conferirCiclo(marco);
      await new Promise<void>((resolver,rejeitar)=>{
        const ws=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}${prefixo}/api/entrevista/ao-vivo`);
        socket.current=ws;
        const prazo=setTimeout(()=>{rejeitar(new Error('Assistente não confirmou a conexão. Tente retomar.'));ws.close();},22000);
        ws.onopen=()=>ws.send(JSON.stringify({csrf,contexto}));
        ws.onerror=()=>{clearTimeout(prazo);rejeitar(new Error('Falha ao conectar. Confira o Tailscale e tente novamente.'));};
        ws.onclose=()=>{clearTimeout(prazo);rejeitar(new Error('Conexão encerrada.'));if(socket.current===ws)falhar('A conexão foi encerrada. A captura foi interrompida; selecione a aba para retomar.');};
        ws.onmessage=mensagem=>{
          if(socket.current!==ws)return;
          const e=JSON.parse(mensagem.data) as EventoEntrevista;
          if(e.sessao){if(sessao.current&&sessao.current!==e.sessao)return;sessao.current=e.sessao;}
          if(typeof e.revisao==='number')revisao.current=Math.max(revisao.current,e.revisao);
          if(e.tipo==='pronto'){clearTimeout(prazo);definirConectada(true);definirConexao('Assistente conectado');resolver();}
          else if(e.tipo==='transcricao'){
            if(e.consolidada){definirTranscricao(t=>[...t,e.texto||''].slice(-300));definirParcial('');}
            else definirParcial(e.texto||'');
          }else if(e.tipo==='gerando'){definirPergunta(e.pergunta||'');definirGerando(true);}
          else if(e.tipo==='pergunta'){definirPergunta(e.texto||'');definirGerando(true);}
          else if(e.tipo==='resposta'){
            if(e.revisao!==revisao.current||e.revisao_pergunta!==revisao.current)return;
            definirHistorico(h=>[...h,e as unknown as RespostaEntrevista].slice(-80));definirGerando(false);
          }else if(e.tipo==='erro')falhar(e.texto||'A sessão foi interrompida.');
          else if(e.tipo==='erro_resposta'){definirErro(e.texto||'Falha na resposta.');definirGerando(false);}
          else if(e.tipo==='automatica'){definirAutomatica(!!e.ativa);definirGerando(false);}
          else if(['descartada','fala_iniciada','contexto','captura_trocada'].includes(e.tipo))definirGerando(false);
          else if(e.tipo==='lacuna'){definirErro(e.texto||'Houve uma lacuna na transcrição.');definirAutomatica(false);definirConexao('Reconectando — confira a lacuna');}
          else if(e.tipo==='sem_pergunta')definirGerando(false);
          else if(e.tipo==='telemetria'||e.tipo==='pong')definirRecebidos(e.bytes_pcm||0);
        };
      });
    })();
    pronta.current=tarefa;
    try{await tarefa;conferirCiclo(marco);}catch(e){if(pronta.current===tarefa)pronta.current=null;conferirCiclo(marco);throw e;}
  }
  async function iniciar(){
    if(iniciando||alterandoFontes.current)return;
    const marco=ciclo.current;
    definirErro('');definirIniciando(true);
    let fluxo:MediaStream|null=null;
    try{
      // O seletor deve abrir diretamente a partir deste clique.
      fluxo=await selecionarAba();
      conferirCiclo(marco);
      if(!fluxo.getAudioTracks().length)throw new Error('Compartilhamento sem áudio. Escolha a aba Teams e habilite “Compartilhar áudio da aba”.');
      const trocando=!!captura.current;
      captura.current?.encerrar();captura.current=null;
      if(!socket.current){revisao.current=0;definirAutomatica(true);}
      await conectar();
      conferirCiclo(marco);
      if(trocando)enviar({tipo:'captura_trocada'});
      const nova=new CapturaEntrevista();captura.current=nova;
      await nova.iniciar(fluxo,(pcm,pico)=>{
        const ws=socket.current;
        if(!ws||ws.readyState!==WebSocket.OPEN||ws.bufferedAmount>320000){falhar('Envio de áudio congestionado. A captura parou para evitar perda silenciosa; retome.');return;}
        ws.send(pcm);
        const agora=Date.now();
        if(agora-momentoSinal.current>180){definirSinal(pico);if(pico>.008)definirUltimoSinal(agora);momentoSinal.current=agora;}
      },falhar);
      conferirCiclo(marco);
      definirCapturando(true);definirConexao('Capturando a aba — Assistente conectado');definirUltimoSinal(0);
    }catch(e){
      for(const faixa of fluxo?.getTracks()||[])faixa.stop();
      if(!montado.current||ciclo.current!==marco)return;
      if(e instanceof DOMException&&e.name==='AbortError')return;
      if(e instanceof DOMException&&e.name==='NotAllowedError'){if(!captura.current&&montado.current)definirConexao('Pronta para iniciar');}
      else falhar(e instanceof Error?e.message:'Não foi possível capturar a aba.');
    }finally{if(montado.current&&ciclo.current===marco)definirIniciando(false);}
  }
  async function perguntar(texto:string,acao='responder'){
    if(texto.trim().length<3||alterandoFontes.current)return;
    const marco=ciclo.current;
    try{definirErro('');await conectar();conferirCiclo(marco);enviar({tipo:'pergunta',texto,acao});definirGerando(true);}
    catch(e){if(!montado.current||ciclo.current!==marco||(e instanceof DOMException&&e.name==='AbortError'))return;falhar(e instanceof Error?e.message:'Falha na pergunta.');}
  }
  function alternarAutomatica(){try{enviar({tipo:'automatica',ativa:!automatica});}catch(e){definirErro((e as Error).message);}}
  function aplicarContexto(){try{if(socket.current)enviar({tipo:'contexto',texto:contexto});definirErro('');}catch(e){definirErro((e as Error).message);}}
  async function atualizarFontes(dados:object){
    if(alterandoFontes.current)return false;
    if(socket.current){definirErro('Encerre a sessão antes de atualizar o conhecimento.');return false;}
    alterandoFontes.current=true;definirAtualizandoFontes(true);
    try{
      const s=await fetch(prefixo+'/api/sessao',{cache:'no-store'});const {csrf}=await s.json();
      if(!s.ok)throw new Error('Não foi possível autenticar a atualização.');
      const r=await fetch(prefixo+'/api/entrevista/fontes',{method:'POST',headers:{'Content-Type':'application/json','X-Luna-CSRF':csrf},body:JSON.stringify(dados)});
      const d=await r.json();if(!r.ok)throw new Error(d.erro||'Não foi possível atualizar o conhecimento.');
      if(!montado.current)return false;
      if(r.status===202||d.estado==='atualizando'){
        const limite=Date.now()+120000;
        while(montado.current&&Date.now()<limite){
          await new Promise(resolver=>setTimeout(resolver,2000));
          if(!montado.current)return false;
          const fontesAtuais=await carregarFontes();
          if(fontesAtuais.sincronizacao?.estado==='erro')throw new Error(fontesAtuais.sincronizacao.mensagem||'A atualização falhou. A base anterior continua disponível.');
          if(fontesAtuais.sincronizacao?.estado!=='atualizando'){definirErro('');return true;}
        }
        if(montado.current){definirErro('');return 'andamento' as const;}
        return false;
      }
      await carregarFontes();definirErro('');return true;
    }catch(e){if(montado.current)definirErro((e as Error).message);return false;}
    finally{alterandoFontes.current=false;if(montado.current)definirAtualizandoFontes(false);}
  }
  async function atualizarDocumento(id:string|undefined,arquivo:File){
    try{
      if(arquivo.size>6000000)throw new Error('Use PDF de até 6 MB.');
      const bytes=new Uint8Array(await arquivo.arrayBuffer());let binario='';for(const b of bytes)binario+=String.fromCharCode(b);
      return await atualizarFontes({...(id?{id}:{}),nome:arquivo.name,pdf:btoa(binario)})===true;
    }catch(e){if(montado.current)definirErro((e as Error).message);return false;}
  }
  async function sincronizarConhecimento(){return atualizarFontes({acao:'sincronizar'});}
  useEffect(()=>{montado.current=true;void carregarFontes().catch(e=>definirErro(e.message));return()=>{montado.current=false;parar();};},[]);
  useEffect(()=>{try{sessionStorage.setItem(CHAVE,JSON.stringify(historico));}catch{}},[historico]);
  useEffect(()=>{const t=setInterval(()=>{if(socket.current?.readyState===WebSocket.OPEN)socket.current.send(JSON.stringify({tipo:'ping'}));},15000);return()=>clearInterval(t);},[]);
  const atual=(selecionada?historico.find(h=>h.id===selecionada):historico.at(-1))||null;
  return {fontes,erro,conexao,conectada,capturando,iniciando,sinal,ultimoSinal,parcial,transcricao,historico,selecionada,definirSelecionada,automatica,pergunta,gerando,contexto,definirContexto,recebidos,atual,iniciar,parar,perguntar,alternarAutomatica,aplicarContexto,atualizarDocumento,sincronizarConhecimento,atualizandoFontes};
}
