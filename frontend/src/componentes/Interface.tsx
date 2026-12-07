import {useEffect,useRef,useState,type ReactNode} from 'react';
import {ArrowLeft,ChevronLeft,ChevronRight,Search,X,Inbox} from 'lucide-react';
import {registrarProtecaoNavegacao} from '../protecaoNavegacao';

export function Selo({children,tom='neutro'}:{children:ReactNode;tom?:string}){return <span className={`selo selo-${tom}`}><span aria-hidden="true"/>{children}</span>;}
export function Vazio({titulo,descricao,children}:{titulo:string;descricao:string;children?:ReactNode}){return <div className="estado-vazio"><Inbox size={28} aria-hidden="true"/><h3>{titulo}</h3><p>{descricao}</p>{children}</div>;}
export function Busca({valor,alterar,rotulo='Buscar',placeholder='Buscar por empresa ou cargo…'}:{valor:string;alterar:(v:string)=>void;rotulo?:string;placeholder?:string}){return <label className="busca"><Search size={17} aria-hidden="true"/><span className="sr-only">{rotulo}</span><input type="search" value={valor} onChange={e=>alterar(e.target.value)} placeholder={placeholder}/></label>;}
export function Paginacao({total,pagina,tamanho=12,alterar}:{total:number;pagina:number;tamanho?:number;alterar:(p:number)=>void}){
  const paginas=Math.max(1,Math.ceil(total/tamanho));
  return <div className="paginacao"><span>{total?`${(pagina-1)*tamanho+1}–${Math.min(pagina*tamanho,total)} de ${total}`:'Nenhum registro'}</span><div><button className="botao-icone" aria-label="Página anterior" disabled={pagina<=1} onClick={()=>alterar(pagina-1)}><ChevronLeft size={17}/></button><span>{pagina} / {paginas}</span><button className="botao-icone" aria-label="Próxima página" disabled={pagina>=paginas} onClick={()=>alterar(pagina+1)}><ChevronRight size={17}/></button></div></div>;
}
export function paginaSegura(valor:string|null,total:number,tamanho=12){return Math.min(Math.max(1,Math.ceil(total/tamanho)),Math.max(1,Number.parseInt(valor||'1',10)||1));}
export function PainelLateral({titulo,subtitulo,children,fechar,largo=false}:{titulo:string;subtitulo?:string;children:ReactNode;fechar:()=>void;largo?:boolean}){
  const referencia=useRef<HTMLDialogElement>(null);
  const confirmacao=useRef<HTMLDialogElement>(null);
  const formulariosAlterados=useRef(new Set<HTMLFormElement>());
  const continuacao=useRef<(()=>void)|null>(null),permitirClique=useRef(false),fechando=useRef(false);
  const [confirmando,setConfirmando]=useState(false);
  const aoFechar=useRef(fechar);aoFechar.current=fechar;
  function haAlteracoes(){formulariosAlterados.current.forEach(f=>{if(!f.isConnected)formulariosAlterados.current.delete(f);});return formulariosAlterados.current.size>0;}
  function podeSair(continuar:()=>void){
    if(!haAlteracoes()){continuar();return;}
    continuacao.current=continuar;setConfirmando(true);
  }
  function fecharSeguro(){podeSair(()=>{
    if(fechando.current)return;fechando.current=true;
    const dialogo=referencia.current;
    if(dialogo&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches){const animacao=dialogo.animate([{transform:'translateX(0)',opacity:1},{transform:'translateX(32px)',opacity:0}],{duration:140,easing:'cubic-bezier(.4,0,1,1)',fill:'forwards'});void animacao.finished.then(()=>aoFechar.current()).catch(()=>aoFechar.current());}
    else aoFechar.current();
  });}
  function descartar(){formulariosAlterados.current.forEach(f=>f.reset());formulariosAlterados.current.clear();setConfirmando(false);const proxima=continuacao.current;continuacao.current=null;proxima?.();}
  useEffect(()=>{if(confirmando)confirmacao.current?.showModal();else confirmacao.current?.close();},[confirmando]);
  useEffect(()=>registrarProtecaoNavegacao({alterado:haAlteracoes,solicitar:podeSair}),[]);
  useEffect(()=>{const sair=(e:BeforeUnloadEvent)=>{if(formulariosAlterados.current.size){e.preventDefault();e.returnValue='';}};window.addEventListener('beforeunload',sair);return()=>window.removeEventListener('beforeunload',sair);},[]);
  useEffect(()=>{const dialogo=referencia.current!;const foco=document.activeElement as HTMLElement|null;dialogo.showModal();document.body.classList.add('com-dialogo');
    if(!window.matchMedia('(prefers-reduced-motion: reduce)').matches)dialogo.animate([{transform:'translateX(44px)',opacity:.35},{transform:'translateX(0)',opacity:1}],{duration:240,easing:'cubic-bezier(.16,1,.3,1)'});
    return()=>{dialogo.close();document.body.classList.remove('com-dialogo');foco?.focus();};},[]);
  return <><dialog ref={referencia} className={`painel-lateral ${largo?'painel-lateral-largo':''}`} aria-label={titulo} onChangeCapture={e=>{const campo=e.target;if((campo instanceof HTMLInputElement||campo instanceof HTMLSelectElement||campo instanceof HTMLTextAreaElement)&&campo.form)formulariosAlterados.current.add(campo.form);}} onResetCapture={e=>{if(e.target instanceof HTMLFormElement)formulariosAlterados.current.delete(e.target);}} onClickCapture={e=>{
    if((e.target as Element).closest('[data-fechar-painel]')){e.preventDefault();e.stopPropagation();fecharSeguro();return;}
    const alvo=(e.target as Element).closest<HTMLElement>('a[href],[role="tab"]');
    if(!alvo)return;if(permitirClique.current){permitirClique.current=false;return;}
    if(formulariosAlterados.current.size){e.preventDefault();e.stopPropagation();podeSair(()=>{permitirClique.current=true;alvo.click();});}
  }} onKeyDown={e=>{
    if(e.key!=='Tab')return;
    const dialogo=referencia.current!;
    const campos=[...dialogo.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex="0"]')].filter(c=>c.getClientRects().length>0);
    const primeiro=campos[0],ultimo=campos[campos.length-1];
    if(!primeiro){e.preventDefault();dialogo.focus();return;}
    if(e.shiftKey&&(document.activeElement===primeiro||!dialogo.contains(document.activeElement))){e.preventDefault();ultimo.focus();}
    else if(!e.shiftKey&&document.activeElement===ultimo){e.preventDefault();primeiro.focus();}
  }} onCancel={e=>{e.preventDefault();fecharSeguro();}} onClick={e=>{if(e.target===referencia.current){const r=referencia.current!.getBoundingClientRect();if(e.clientX<r.left)fecharSeguro();}}}>
    <header className="topo-detalhe"><div><h2>{titulo}</h2>{subtitulo&&<p className="metadado-detalhe">{subtitulo}</p>}</div><button className="botao-icone" aria-label="Fechar painel" onClick={fecharSeguro}><X size={20}/></button></header><div className="corpo-detalhe">{children}</div>
  </dialog><dialog ref={confirmacao} className="confirmacao-rascunho" aria-labelledby="titulo-rascunho" onCancel={e=>{e.preventDefault();setConfirmando(false);continuacao.current=null;}}><h2 id="titulo-rascunho">Há alterações ainda não registradas</h2><p>Continue editando ou descarte o rascunho para sair deste contexto.</p><div className="acoes"><button className="botao secundario" onClick={()=>{setConfirmando(false);continuacao.current=null;}}>Continuar editando</button><button className="botao primario" onClick={descartar}>Descartar e continuar</button></div></dialog></>;
}
export function Voltar({onClick}:{onClick:()=>void}){return <button className="botao-texto" onClick={onClick}><ArrowLeft size={16}/>Voltar à lista</button>;}
export function CampoDados({rotulo,children}:{rotulo:string;children:ReactNode}){return <div className="campo-dados"><dt>{rotulo}</dt><dd>{children||'Não informado'}</dd></div>;}
