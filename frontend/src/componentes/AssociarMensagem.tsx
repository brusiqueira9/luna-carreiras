import {useRef,useState,type FormEvent} from 'react';
import {obterJson,prefixoAplicacao} from '../cliente';
import {normalizar} from '../dados';
import type {Candidatura,Comunicacao} from '../tipos';
import {usarComandoPendente} from '../usarComandoPendente';
import {Busca,PainelLateral} from './Interface';
export function AssociarMensagem({mensagem,candidaturas,atualizar,fechar}:{mensagem:Comunicacao;candidaturas:Candidatura[];atualizar:()=>Promise<void>;fechar:()=>void}){
 const [busca,setBusca]=useState(''),[destino,setDestino]=useState(''),[erroConsulta,setErroConsulta]=useState('');
 const formulario=useRef<HTMLFormElement>(null);
 const comando=usarComandoPendente('luna-carreiras.mensagem.associacao.v1.'+mensagem.id,async p=>{
  await obterJson(prefixoAplicacao()+'/api/acompanhamento?candidatura_id='+encodeURIComponent(String(p.corpo.candidatura_id)));
  formulario.current?.reset();await atualizar();fechar();
 });
 const escolhida=candidaturas.find(c=>c.id===(comando.pedido?.corpo.candidatura_id||destino));
 async function enviar(e:FormEvent){e.preventDefault();setErroConsulta('');try{const d=await obterJson<{revisao:number}>(prefixoAplicacao()+'/api/acompanhamento?candidatura_id='+encodeURIComponent(destino));await comando.salvar('acompanhamento',{acao:'associar',mensagem_id:mensagem.id,candidatura_id:destino,revisao:d.revisao});}catch{setErroConsulta('Não foi possível consultar a candidatura. Tente novamente antes de associar.');}}
 return <PainelLateral titulo="Associar mensagem a uma candidatura" subtitulo={mensagem.assunto} fechar={()=>{if(!comando.ocupado)fechar();}}>
  <p>Confira a mensagem e escolha o processo correto. Uma negativa explícita é verificada após a associação; não é inferida pelo nome da empresa.</p>
  {mensagem.conteudo?<p className="texto-longo evidencia-preservada">{mensagem.conteudo}</p>:<p className="aviso alerta">O corpo da mensagem não foi importado. Confira o e-mail original antes de confirmar o vínculo.</p>}
  {(comando.erro||erroConsulta)&&<p className="aviso erro" role="alert">{comando.erro||erroConsulta}</p>}
  {comando.pedido&&<div className="aviso alerta" role="status"><p>{comando.pedido.aceito?'Associação registrada; consulte o resultado.':'Há uma tentativa aguardando confirmação. A conferência reutiliza a mesma chave.'}</p><p>{escolhida?.empresa} · {escolhida?.vaga}</p><button className="botao secundario" disabled={comando.ocupado} onClick={()=>void comando.recuperar()}>Conferir associação</button></div>}
  <form ref={formulario} className="acomp-form" onSubmit={enviar} onReset={()=>{setBusca('');setDestino('');}}><fieldset disabled={comando.ocupado||!!comando.pedido}>
   <Busca valor={busca} alterar={setBusca} rotulo="Filtrar candidaturas para associação"/>
   <label>Candidatura<select required value={destino} onChange={e=>setDestino(e.target.value)}><option value="">Escolha a candidatura</option>{candidaturas.filter(c=>c.id===destino||normalizar(c.empresa+' '+c.vaga).includes(normalizar(busca))).map(c=><option key={c.id} value={c.id}>{c.empresa} · {c.vaga} · {c.id.slice(0,8)}</option>)}</select></label>
   {escolhida&&<p>Destino: {escolhida.empresa} · {escolhida.vaga}<br/><small>{escolhida.id}</small></p>}
   <label className="acomp-conferencia"><input type="checkbox" required/>Conferi o e-mail e a candidatura de destino.</label>
   <button className="botao primario" disabled={!destino||comando.ocupado}>{comando.ocupado?'Associando…':'Confirmar associação'}</button>
  </fieldset></form>
 </PainelLateral>;
}
