import {useRef,useState} from 'react';
import {ArrowRight,Check,Link2,Undo2,ShieldCheck,History,ListChecks,ChevronRight} from 'lucide-react';
import {executarComando} from './cliente';
import type {PainelInicial,Pendencia} from './tipos';
import type {Filtros} from './navegacao';
import {Busca,CampoDados,Paginacao,paginaSegura,PainelLateral,Selo,Vazio} from './componentes/Interface';
import {dataHumana,nomesEventos,normalizar} from './dados';

function DetalheRevisao({item,dados,historico,fechar,concluir}:{item:Pendencia;dados:PainelInicial;historico:boolean;fechar:()=>void;concluir:()=>Promise<void>}){
  const formulario=useRef<HTMLFormElement>(null);
  const [acao,setAcao]=useState(historico?'desfazer':'relevante');
  const [destino,setDestino]=useState('');const [busca,setBusca]=useState('');
  const [confirmando,setConfirmando]=useState(false);const [ocupado,setOcupado]=useState(false);const [erro,setErro]=useState('');
  const revisavel=item.tipo==='associacao_mensagem'||historico;
  const candidatura=dados.candidaturas.find(c=>c.id===destino);
  const auditoria=dados.auditoria.filter(e=>e.detalhe_sanitizado.includes(item.id));
  async function confirmar(){
    setOcupado(true);setErro('');
    try{await executarComando('revisar',{id:item.id,acao,candidatura:destino||undefined});formulario.current?.reset();await concluir();fechar();}
    catch(e){setErro(e instanceof Error?e.message:'Não foi possível registrar a revisão.');}
    finally{setOcupado(false);}
  }
  return <PainelLateral titulo={historico?'Revisão registrada':'Revisar pendência'} subtitulo="Decisão humana" fechar={()=>{if(!ocupado)fechar();}}>
    <Selo tom={historico?'sucesso':item.tipo.includes('conflito')?'erro':'alerta'}>{historico?'Revisada':item.tipo.includes('conflito')?'Conflito':'Aguardando decisão'}</Selo>
    <section className="bloco-detalhe"><h3>Contexto preservado</h3><p className="texto-longo">{item.descricao}</p></section>
    <dl className="grade-dados"><CampoDados rotulo="Tipo">{item.tipo.replaceAll('_',' ')}</CampoDados><CampoDados rotulo={historico?'Revisada em':'Registrada em'}>{dataHumana(historico?item.resolvido_em:item.criado_em,true)}</CampoDados></dl>
    {erro&&<div className="aviso erro" role="alert">{erro}</div>}
    <form ref={formulario} onSubmit={e=>e.preventDefault()} onReset={()=>{setAcao(historico?'desfazer':'relevante');setDestino('');setBusca('');setConfirmando(false);}}>
    {revisavel&&!confirmando&&<section className="bloco-detalhe"><h3>{historico?'Reabrir esta decisão':'Como tratar este registro?'}</h3>
      {historico?<p>Desfazer restaura a classificação anterior e reabre a pendência, preservando a auditoria.</p>:<fieldset className="opcoes-revisao"><legend className="sr-only">Decisão da revisão</legend>{[['relevante','Manter como profissional','Conservar a mensagem relevante, sem presumir vínculo.'],['descartar','Não é profissional','Ocultar das mensagens profissionais na Luna.'],['associar','Associar a uma candidatura','Escolher o processo sustentado pelas evidências.']].map(([id,t,d])=><label key={id} className={acao===id?'escolhida':''}><input type="radio" name="decisao" value={id} checked={acao===id} onChange={()=>setAcao(id)}/><span><strong>{t}</strong><small>{d}</small></span></label>)}</fieldset>}
      {acao==='associar'&&<><Busca valor={busca} alterar={setBusca} rotulo="Filtrar candidaturas para associação" placeholder="Filtrar empresa ou cargo…"/><label className="campo-formulario">Candidatura<select aria-label="Candidatura" value={destino} onChange={e=>setDestino(e.target.value)}><option value="">Escolha a candidatura</option>{dados.candidaturas.filter(c=>normalizar(c.empresa+' '+c.vaga).includes(normalizar(busca))||c.id===destino).map(c=><option key={c.id} value={c.id}>{c.empresa} · {c.vaga}</option>)}</select></label></>}
      <button type="button" className="botao primario largura-total" disabled={acao==='associar'&&!destino} onClick={()=>setConfirmando(true)}>{historico?<Undo2 size={16}/>:<Check size={16}/>} {historico?'Desfazer revisão':'Conferir decisão'}</button>
    </section>}
    {confirmando&&<section className="confirmacao" aria-label="Confirmar decisão"><h3>{historico?'Desfazer esta revisão?':'Confirmar a decisão?'}</h3><p>{acao==='associar'?`A mensagem será vinculada a ${candidatura?.empresa} · ${candidatura?.vaga}.`:acao==='descartar'?'A mensagem será classificada como não profissional na Luna.':acao==='desfazer'?'A classificação anterior será restaurada e a pendência reaberta.':'A mensagem será mantida como profissional e a pendência encerrada.'}</p><p>A caixa postal Zoho permanece inalterada.</p><div className="acoes"><button type="button" className="botao secundario" disabled={ocupado} onClick={()=>setConfirmando(false)}>Voltar</button><button type="button" className="botao primario" disabled={ocupado} onClick={()=>void confirmar()}>{ocupado?'Registrando…':historico?'Confirmar desfazer':'Confirmar revisão'}</button></div></section>}
    </form>
    {!revisavel&&<div className="nota-contexto"><ListChecks size={18}/><p>Este tipo de conflito exige análise da origem. Não há comando de consolidação disponível para ele.</p></div>}
    {auditoria.length>0&&<section className="bloco-detalhe"><h3>Histórico desta decisão</h3><ol className="linha-tempo">{auditoria.slice(0,8).map(e=><li key={e.id}><span className="marcador-tempo"/><div><small>{dataHumana(e.criado_em,true)}</small><h4>{nomesEventos[e.evento]||e.evento.replaceAll('_',' ')}</h4><p>{e.resultado.replaceAll('_',' ')}</p></div></li>)}</ol></section>}
    <p className="nota-leitura"><ShieldCheck size={16}/>Revisão interna, auditável e reversível quando suportada.</p>
  </PainelLateral>;
}

export function Revisoes({dados,navegacao,atualizar}:{dados:PainelInicial;navegacao:Filtros;atualizar:()=>Promise<void>}){
  const {filtros,alterar}=navegacao;const historico=filtros.get('aba')==='historico';
  const [mensagem,setMensagem]=useState('');
  const fonte=historico?dados.revisoes:dados.pendencias;
  const itens=fonte.filter(p=>normalizar(p.descricao).includes(normalizar(filtros.get('busca')||''))&&(!filtros.get('tipo')||p.tipo===filtros.get('tipo'))).sort((a,b)=>(filtros.get('ordem')==='antigas'?1:-1)*(a.criado_em||a.resolvido_em||'').localeCompare(b.criado_em||b.resolvido_em||''));
  const pagina=paginaSegura(filtros.get('pagina'),itens.length,10);
  const selecionada=fonte.find(p=>p.id===filtros.get('selecionado'));
  return <>
    {mensagem&&<div className="aviso sucesso" role="status"><Check size={16}/>{mensagem}</div>}
    <div className="abas abas-pagina"><button className={!historico?'selecionado':''} aria-pressed={!historico} onClick={()=>{alterar('aba','');alterar('selecionado','');}}><ListChecks size={17}/>Para revisar<span>{dados.pendencias.length}</span></button><button className={historico?'selecionado':''} aria-pressed={historico} onClick={()=>{alterar('aba','historico');alterar('selecionado','');}}><History size={17}/>Histórico reversível<span>{dados.revisoes.length}</span></button></div>
    <section className="superficie"><div className="barra-filtros"><Busca valor={filtros.get('busca')||''} alterar={v=>alterar('busca',v)} rotulo="Buscar pendência" placeholder="Buscar no contexto das pendências…"/><label className="filtro"><span>Tipo</span><select aria-label="Tipo" value={filtros.get('tipo')||''} onChange={e=>alterar('tipo',e.target.value)}><option value="">Todos os tipos</option>{[...new Set(fonte.map(p=>p.tipo))].map(t=><option key={t} value={t}>{t.replaceAll('_',' ')}</option>)}</select></label><label className="filtro"><span>Ordem</span><select aria-label="Ordem" value={filtros.get('ordem')||'recentes'} onChange={e=>alterar('ordem',e.target.value)}><option value="recentes">Mais recentes</option><option value="antigas">Mais antigas primeiro</option></select></label></div>
      {!itens.length?<Vazio titulo={historico?'Nenhuma revisão reversível':'Nenhuma pendência neste filtro'} descricao={historico?'As decisões compatíveis com desfazer aparecerão aqui após a revisão.':'Revise os filtros ou acompanhe as próximas sincronizações.'}/>:<ul className="lista-decisoes">{itens.slice((pagina-1)*10,pagina*10).map(p=><li key={p.id}><button onClick={()=>alterar('selecionado',p.id)}><span className={'icone-decisao '+(p.tipo.includes('conflito')?'critica':'')}><Link2 size={19}/></span><div><strong>{p.descricao}</strong><p>{p.tipo.replaceAll('_',' ')} · {dataHumana(p.criado_em||p.resolvido_em)}</p></div><Selo tom={historico?'sucesso':p.tipo.includes('conflito')?'erro':'alerta'}>{historico?'Revisada':p.tipo.includes('conflito')?'Conflito':'Revisar'}</Selo><ChevronRight size={17}/></button></li>)}</ul>}
      <Paginacao total={itens.length} pagina={pagina} tamanho={10} alterar={p=>alterar('pagina',String(p))}/>
    </section>
    <p className="nota-pagina"><ArrowRight size={14}/>A classificação organiza a Luna. Nenhuma decisão envia ou modifica mensagens na fonte.</p>
    {selecionada&&<DetalheRevisao key={selecionada.id} item={selecionada} dados={dados} historico={historico} fechar={()=>alterar('selecionado','')} concluir={async()=>{await atualizar();setMensagem(historico?'Revisão desfeita. A pendência foi reaberta.':'Decisão registrada com auditoria.');}}/>}
  </>;
}

