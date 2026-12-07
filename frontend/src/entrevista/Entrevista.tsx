import {useEffect,useMemo,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {ArrowLeft,AudioLines,FileCheck2,History,Pause,PictureInPicture2,Play,Radio,RefreshCw,Square,Upload,X} from 'lucide-react';
import {usarEntrevista} from './usarEntrevista';
import type {RespostaEntrevista} from './tipos';
import './estilos.css';

function Leitura({resposta,gerando}:{resposta:RespostaEntrevista|null;gerando:boolean}){
  return <div className="entrevista-leitura">
    {resposta?<><p className="entrevista-pergunta">{resposta.pergunta}</p><p className="entrevista-resposta">{resposta.resposta}</p>
      {resposta.limitacao&&<p className="entrevista-limite">{resposta.limitacao}</p>}
      <details className="entrevista-fundamento"><summary>Fontes de sustentação · {resposta.fontes.length}</summary>
        {resposta.fontes.map((f,i)=><blockquote key={i}><strong>{f.id}</strong><p>{f.trecho}</p></blockquote>)}
        <small>Contexto {resposta.fontes_versao} · geração {(resposta.geracao_ms/1000).toFixed(1)} s</small>
      </details></>:<div className="entrevista-vazia"><AudioLines size={28}/><h2>A próxima resposta aparece aqui</h2><p>Compartilhe o áudio da aba ou escreva uma pergunta para começar.</p></div>}
    {gerando&&<p className="entrevista-processando" role="status">Preparando a próxima resposta…</p>}
  </div>;
}

export function Entrevista(){
  const e=usarEntrevista();
  const [manual,definirManual]=useState(''),[compacta,definirCompacta]=useState(false),[janela,definirJanela]=useState<Window|null>(null),[aviso,definirAviso]=useState('');
  const [buscaFontes,definirBuscaFontes]=useState(''),[limiteFontes,definirLimiteFontes]=useState(30);
  const janelaRef=useRef<Window|null>(null);
  const [agora,definirAgora]=useState(Date.now());
  useEffect(()=>{const t=setInterval(()=>definirAgora(Date.now()),1500);return()=>{clearInterval(t);janelaRef.current?.close();};},[]);
  async function destacar(){
    try{
      if(janelaRef.current&&!janelaRef.current.closed){janelaRef.current.focus();return;}
      const recurso=(window as Window&{documentPictureInPicture?:{requestWindow:(opcoes:{width:number;height:number})=>Promise<Window>}}).documentPictureInPicture;
      const nova=recurso?await recurso.requestWindow({width:490,height:410}):window.open('','entrevista-compacta','popup,width=490,height=450');
      if(!nova){definirCompacta(true);definirAviso('Janela bloqueada. O modo compacto está aberto aqui; posicione o navegador ao lado do Teams.');return;}
      nova.document.title='Entrevista · Luna Carreiras';
      for(const folha of document.querySelectorAll('link[rel="stylesheet"],style'))nova.document.head.appendChild(folha.cloneNode(true));
      nova.document.body.className='entrevista-destacada';
      nova.addEventListener('pagehide',()=>{definirJanela(null);janelaRef.current=null;},{once:true});
      janelaRef.current=nova;definirJanela(nova);
      if(!recurso)definirAviso('Janela compacta aberta. Posicione-a ao lado da câmera; este navegador não oferece janela sempre visível.');
    }catch{definirCompacta(true);definirAviso('O painel destacável está indisponível. Use este modo compacto ao lado do Teams.');}
  }
  const comSinal=e.capturando&&e.ultimoSinal>0&&agora-e.ultimoSinal<3500;
  const fontesFiltradas=useMemo(()=>{
    const busca=buscaFontes.trim().toLocaleLowerCase('pt-BR');
    return (e.fontes?.fontes||[]).filter(f=>!busca||[f.nome,f.origem,f.categoria,f.natureza].join(' ').toLocaleLowerCase('pt-BR').includes(busca));
  },[e.fontes?.fontes,buscaFontes]);
  const categorias=useMemo(()=>{
    const nomes:Record<string,string>={curriculo:'Currículos',carreira:'Carreira',habilidades:'Habilidades',projeto:'Projetos',documento:'Documentos',cerebro:'Cérebro'};
    const contagens:Record<string,number>={};
    for(const fonte of e.fontes?.fontes||[]){const nome=nomes[fonte.categoria||'']||'Outras fontes';contagens[nome]=(contagens[nome]||0)+1;}
    return Object.entries(contagens).map(([nome,total])=>`${nome}: ${total}`).join(' · ');
  },[e.fontes?.fontes]);
  const fontesBloqueadas=e.conectada||e.iniciando||e.atualizandoFontes;
  return <div className={'entrevista '+(compacta?'entrevista-compacta':'')}>
    <div className="entrevista-controles">
      <div className="entrevista-conexao" role="status"><span className={'entrevista-luz '+(e.capturando?'ativa':'')}/><span>{e.conexao}</span></div>
      <div className="entrevista-acoes">
        <button className="botao primario" disabled={e.iniciando||e.atualizandoFontes||!e.fontes} onClick={()=>void e.iniciar()}><Play size={15}/>{e.iniciando?'Aguardando seleção…':e.capturando?'Trocar aba':'Selecionar aba e iniciar'}</button>
        {e.capturando&&<button className="botao secundario" onClick={()=>e.parar()}><Square size={14}/>Interromper captura</button>}
        {e.conectada&&!e.capturando&&<button className="botao secundario" onClick={()=>e.parar('Sessão encerrada.')}><Square size={14}/>Encerrar sessão</button>}
        <button className="botao secundario" disabled={!e.capturando} onClick={e.alternarAutomatica}>{e.automatica?<Pause size={15}/>:<Play size={15}/>} {e.automatica?'Suspender respostas':'Reativar respostas'}</button>
        <button className="botao secundario" onClick={()=>void destacar()}><PictureInPicture2 size={16}/>Destacar leitura</button>
        <button className="botao-texto" onClick={()=>definirCompacta(!compacta)}>{compacta?'Mostrar página completa':'Modo compacto'}</button>
      </div>
      <div className="entrevista-sinal"><AudioLines size={16}/><meter min="0" max="1" value={Math.min(1,e.sinal*4)} aria-label="Nível de áudio da aba"/><span>{e.capturando?(comSinal?'Sinal de áudio recebido':'Sem sinal agora — confira o áudio da aba'):'Áudio da aba, sem usar seu microfone'}</span><small>{e.recebidos>0?`${Math.round(e.recebidos/1024)} KB recebidos no servidor`:''}</small></div>
    </div>
    {e.erro&&<div role="alert" className="aviso erro">{e.erro}</div>}
    {aviso&&<div role="status" className="aviso">{aviso}<button className="botao-icone" aria-label="Fechar aviso" onClick={()=>definirAviso('')}><X size={15}/></button></div>}
    {!e.automatica&&<p className="aviso alerta">Respostas automáticas suspensas. A transcrição continua enquanto a captura estiver ativa. Perguntas manuais continuam disponíveis.</p>}
    <div className="entrevista-corpo">
      <section className="entrevista-principal" aria-label="Acompanhamento da entrevista">
        <header className="entrevista-cabecalho"><h2>{e.selecionada?'Resposta do histórico':'Acompanhamento ao vivo'}</h2>{e.selecionada?<button className="botao-texto" onClick={()=>e.definirSelecionada(null)}><Radio size={15}/>Voltar ao vivo</button>:<span className="entrevista-somente-texto">Somente texto</span>}</header>
        {e.gerando&&e.pergunta&&<p className="entrevista-reconhecida"><strong>Pergunta reconhecida</strong>{e.pergunta}</p>}
        <Leitura resposta={e.atual} gerando={e.gerando}/>
        {e.atual&&<div className="entrevista-refinar">{['Mais curta','Aprofundar','Dar um exemplo'].map(acao=><button key={acao} className="botao secundario" disabled={e.gerando} onClick={()=>{e.definirSelecionada(null);void e.perguntar(e.atual!.pergunta,acao.toLocaleLowerCase('pt-BR'));}}>{acao}</button>)}</div>}
        <form className="entrevista-manual" onSubmit={ev=>{ev.preventDefault();e.definirSelecionada(null);void e.perguntar(manual);}}>
          <label htmlFor="pergunta-manual">Corrigir a pergunta ou perguntar manualmente</label>
          <textarea id="pergunta-manual" rows={2} maxLength={2400} value={manual} onChange={ev=>definirManual(ev.target.value)} placeholder="Ex.: Como você investigaria uma falha de DNS?"/>
          <div><button type="button" className="botao-texto" disabled={!e.pergunta} onClick={()=>definirManual(e.pergunta)}>Usar pergunta reconhecida</button><button className="botao primario" disabled={manual.trim().length<3||!e.fontes||e.atualizandoFontes}>Responder a esta pergunta</button></div>
        </form>
      </section>
      <aside className="entrevista-historico" aria-label="Histórico de perguntas e respostas"><header><History size={17}/><h2>Perguntas e respostas</h2><span>{e.historico.length}</span></header>
        {e.historico.length?<ol>{[...e.historico].reverse().map(h=><li key={h.id}><button aria-current={e.atual?.id===h.id?'true':undefined} className={e.atual?.id===h.id?'selecionada':''} onClick={()=>e.definirSelecionada(h.id)}><strong>{h.pergunta}</strong><span>{h.resposta.slice(0,100)}{h.resposta.length>100?'…':''}</span></button></li>)}</ol>:<p className="entrevista-ajuda">As perguntas reconhecidas ficam aqui. Consultar uma anterior mantém a leitura estável enquanto a escuta continua.</p>}
      </aside>
    </div>
    <details className="entrevista-transcricao" open><summary>Transcrição da aba · texto provisório em itálico</summary><div role="log" aria-label="Transcrição consolidada" aria-live="off">{e.transcricao.length?e.transcricao.map((t,i)=><p key={i}>{t}</p>):<p>A transcrição aparece quando houver fala no áudio compartilhado.</p>}<p className="entrevista-provisoria" aria-label="Transcrição provisória">{e.parcial}</p></div><small>Uma única faixa de áudio; sem identificação individual de falantes. A transcrição permanece somente nesta página.</small></details>
    <details className="entrevista-fontes" open><summary><FileCheck2 size={17}/>Conhecimento de carreira e contexto</summary>
      {!e.fontes?<p>Carregando o conhecimento de carreira…</p>:<>
        <p className="entrevista-ajuda">{e.fontes.fontes.length.toLocaleString('pt-BR')} fontes disponíveis · {categorias}. A cada pergunta, a Luna consulta os trechos relevantes do seu histórico, habilidades e projetos.</p>
        <div className="entrevista-base-acoes">
          <button className="botao secundario" disabled={fontesBloqueadas} onClick={()=>void e.sincronizarConhecimento().then(atualizada=>{if(atualizada==='andamento')definirAviso('A atualização continua em segundo plano. Você já pode usar a base atual; consulte as fontes novamente mais tarde.');else if(atualizada)definirAviso('Conhecimento atualizado. A próxima sessão utilizará as fontes disponíveis no painel.');})}><RefreshCw size={14}/>{e.atualizandoFontes?'Atualizando conhecimento…':'Atualizar conhecimento'}</button>
          <label className={'botao secundario entrevista-upload '+(fontesBloqueadas?'desabilitado':'')}><Upload size={14}/>Adicionar currículo<input type="file" accept="application/pdf" aria-label="Adicionar currículo em PDF" disabled={fontesBloqueadas} onChange={ev=>{const arquivo=ev.target.files?.[0];if(arquivo)void e.atualizarDocumento(undefined,arquivo).then(atualizada=>{if(atualizada)definirAviso('Currículo adicionado. Ele estará disponível na próxima sessão.');});ev.target.value='';}}/></label>
        </div>
        {e.atualizandoFontes&&<p className="entrevista-ajuda" role="status">Consultando as fontes. Você pode iniciar a entrevista assim que a atualização terminar.</p>}
        {e.fontes.sincronizacao?.mensagem&&<p className="entrevista-ajuda">{e.fontes.sincronizacao.mensagem}</p>}
        <details className="entrevista-acervo"><summary>Consultar fontes carregadas</summary>
          <label htmlFor="busca-fontes-entrevista">Buscar currículo, habilidade ou projeto</label>
          <input id="busca-fontes-entrevista" className="entrevista-busca-fontes" type="search" value={buscaFontes} onChange={ev=>{definirBuscaFontes(ev.target.value);definirLimiteFontes(30);}} placeholder="Ex.: infraestrutura, formação, AthonPace…"/>
          <p className="entrevista-ajuda">{fontesFiltradas.length.toLocaleString('pt-BR')} fonte(s) encontrada(s){fontesFiltradas.length>limiteFontes?` · mostrando ${limiteFontes}`:''}</p>
          {fontesFiltradas.length?<ul>{fontesFiltradas.slice(0,limiteFontes).map(f=><li key={f.id}><div><strong>{f.nome}</strong><span>{f.caracteres.toLocaleString('pt-BR')} caracteres carregados{f.paginas?` · ${f.paginas} página(s)`:''}{f.atualidade?` · ${f.atualidade}`:''}</span><details><summary>Origem e versão</summary>{[...new Set([f.origem,...(f.origens||[])])].map(origem=><p key={origem}>{origem}</p>)}<p>{f.natureza}</p><code>{f.versao}</code></details></div>{['curriculo','documento'].includes(f.categoria||'')&&f.editavel!==false&&<label className={'botao secundario entrevista-upload '+(fontesBloqueadas?'desabilitado':'')}><Upload size={14}/>Atualizar PDF<input type="file" accept="application/pdf" aria-label={'Atualizar '+f.nome} disabled={fontesBloqueadas} onChange={ev=>{const arquivo=ev.target.files?.[0];if(arquivo)void e.atualizarDocumento(f.id,arquivo).then(atualizada=>{if(atualizada)definirAviso('Documento atualizado. A próxima sessão utilizará a nova versão.');});ev.target.value='';}}/></label>}</li>)}</ul>:<p className="entrevista-ajuda">Nenhuma fonte corresponde à busca.</p>}
          {fontesFiltradas.length>limiteFontes&&<button className="botao secundario" onClick={()=>definirLimiteFontes(limite=>limite+30)}>Mostrar mais fontes</button>}
        </details>
        <p className="entrevista-ajuda">Base atualizada em {new Date(e.fontes.atualizado).toLocaleString('pt-BR')}. As fontes são fixadas ao iniciar a sessão. Encerre a sessão para atualizá-las. Contatos são omitidos do contexto enviado.</p>
      </>}
      <label htmlFor="contexto-entrevista">Contexto desta entrevista (opcional)</label><textarea id="contexto-entrevista" maxLength={3000} rows={2} value={e.contexto} onChange={ev=>e.definirContexto(ev.target.value)} placeholder="Informe a vaga, a empresa ou o foco da conversa. Sem preenchimento, a Luna utiliza seu conhecimento geral de carreira."/><button className="botao secundario" onClick={()=>{e.aplicarContexto();definirAviso('Contexto aplicado às próximas perguntas.');}}>Aplicar contexto</button>
      <p className="entrevista-ajuda">Escolha a aba do Teams e habilite o áudio da aba. O áudio da reunião continua nos fones. Nenhuma imagem é enviada. Áudio e fontes profissionais selecionadas são processados pelo Assistente; nenhuma ferramenta doméstica está disponível.</p>
      {e.fontes&&<small>{e.fontes.modelo_transcricao} · {e.fontes.modelo_resposta} · {e.fontes.versao_aplicacao}</small>}
    </details>
    <p className="entrevista-privacidade">O histórico de respostas permanece nesta aba até o fim da sessão do navegador. Ao sair desta página, a captura é encerrada. O painel pode aparecer em compartilhamentos ou gravações.</p>
    {janela&&createPortal(<main className="entrevista-janela"><header><strong>Entrevista · Luna Carreiras</strong><span>{e.capturando?'Captura ativa':'Captura parada'}</span></header><Leitura resposta={e.atual} gerando={e.gerando}/>{e.selecionada&&<button className="botao secundario" onClick={()=>e.definirSelecionada(null)}><ArrowLeft size={15}/>Voltar ao vivo</button>}<button className="botao-texto" onClick={()=>janela.close()}>Recolher painel</button></main>,janela.document.body)}
  </div>;
}
