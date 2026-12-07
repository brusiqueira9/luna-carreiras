import {useEffect,useRef,useState} from 'react';
import {ArrowUpRight,BriefcaseBusiness,Search,X} from 'lucide-react';
import type {Candidatura} from '../tipos';
import {lerEvidencia,normalizar} from '../dados';

export function BuscaGlobal({candidaturas,fechar}:{candidaturas:Candidatura[];fechar:()=>void}){
 const [busca,setBusca]=useState('');
 const dialogo=useRef<HTMLDialogElement>(null);
 const resultados=candidaturas.filter(c=>normalizar(c.empresa+' '+c.vaga+' '+lerEvidencia(c).codigo).includes(normalizar(busca))).slice(0,8);
 useEffect(()=>{const foco=document.activeElement as HTMLElement|null;const elemento=dialogo.current!;elemento.showModal();if(!matchMedia('(prefers-reduced-motion: reduce)').matches)elemento.animate([{transform:'translateY(-6px) scale(.985)',opacity:.4},{transform:'translateY(0) scale(1)',opacity:1}],{duration:180,easing:'cubic-bezier(.16,1,.3,1)'});return()=>{elemento.close();foco?.focus();};},[]);
 function abrir(id:string){window.location.hash='#/candidaturas?selecionado='+encodeURIComponent(id);fechar();}
 return <dialog className="busca-global" ref={dialogo} aria-label="Buscar na Luna" onCancel={e=>{e.preventDefault();fechar();}}>
  <header><Search size={18} aria-hidden="true"/><label className="sr-only" htmlFor="consulta-global">Empresa, cargo ou identificador</label><input id="consulta-global" autoFocus placeholder="Buscar candidatura ou processo…" value={busca} onChange={e=>setBusca(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&resultados[0]){e.preventDefault();abrir(resultados[0].id);}}}/><button className="botao-icone" aria-label="Fechar busca" onClick={fechar}><X size={17}/></button></header>
  <div className="resultados-busca-global">{resultados.length?resultados.map(c=><button key={c.id} onClick={()=>abrir(c.id)}><BriefcaseBusiness size={15}/><span><strong>{c.vaga}</strong><small>{c.empresa}</small></span><small>{lerEvidencia(c).codigo}</small><ArrowUpRight size={14}/></button>):<p>Nenhuma candidatura encontrada. Tente outra empresa, cargo ou código.</p>}</div>
  <footer><span>{resultados.length} resultados neste recorte</span><span><kbd>Enter</kbd> abrir <kbd>Esc</kbd> fechar</span></footer>
 </dialog>;
}
