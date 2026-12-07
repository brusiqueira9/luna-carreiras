import {rotuloAcao} from './resumoAcao';
import {useState} from 'react';
import {ArrowRight,CalendarDays,ChevronRight,Inbox,Mail,Plus} from 'lucide-react';
import type {PainelInicial} from './tipos';
import {dataHumana,diaPaulista,horaHumana,processosEncerrados,lerEvidencia,nomesProcessos} from './dados';
import {Selo} from './componentes/Interface';
import {usarAcoesCandidaturas} from './usarAcoesCandidaturas';
export function VisaoGeral({dados,atualizado=''}:{dados:PainelInicial;atualizado?:string}){
 const agora=Date.now(),hoje=diaPaulista(new Date());
 const emEtapa=dados.candidaturas.filter(c=>c.processo==='etapa'),aguardando=dados.candidaturas.filter(c=>c.processo==='aguardando');
 const proximos=dados.agenda.filter(a=>!['cancelado','realizado'].includes(a.situacao)&&new Date(a.fim).getTime()>=agora).sort((a,b)=>a.inicio.localeCompare(b.inicio));
 const mensagens=dados.comunicacoes.filter(m=>m.situacao==='ambigua');
 const [pagina,setPagina]=useState(0);
 const ativos=dados.candidaturas.filter(c=>!processosEncerrados.has(c.processo||'')).sort((a,b)=>(a.prazo_acao||'99999').localeCompare(b.prazo_acao||'99999'));
 const indice=Math.min(pagina,Math.max(0,Math.ceil(ativos.length/8)-1));
 const lista=ativos.slice(indice*8,indice*8+8);
 const acoes=usarAcoesCandidaturas(lista,atualizado);
 return <div className="rotina"><nav className="recortes-rotina" aria-label="Resumo do acompanhamento">
  {[['Candidaturas',dados.candidaturas.length,''],['Em etapa',emEtapa.length,'?estado=etapa'],['Aguardando retorno',aguardando.length,'?estado=aguardando'],['Agenda futura',proximos.length,'#/agenda']].map(([nome,total,consulta])=><a key={nome} href={String(consulta).startsWith('#')?String(consulta):'#/candidaturas'+consulta}><strong>{total}</strong><span>{nome}</span><ChevronRight size={14}/></a>)}
 </nav><div className="rotina-colunas"><div className="rotina-principal">
  <section className="bloco-trabalho"><header className="secao-trabalho"><div><h2>Próximos passos</h2><p>Confira o histórico e registre o próximo passo.</p></div><a className="botao-texto" href="#/candidaturas">Ver candidaturas<ArrowRight size={15}/></a></header>
   <div className="lista-trabalho">{lista.map(c=><a className="linha-trabalho" key={c.id} href={'#/candidaturas?selecionado='+c.id}><span className="estado-linha" aria-hidden="true"/><div><strong>{c.empresa}</strong><span>{c.vaga}</span><small>{c.proximo_passo||acoes[c.id]?.proximoPasso||'Consultando próximo passo…'}</small>{(c.responsavel_acao||c.prazo_acao)&&<small>{rotuloAcao(c.responsavel_acao,c.prazo_acao,hoje)}</small>}</div><div className="linha-trabalho-meta"><Selo tom={c.processo==='etapa'?'sucesso':'neutro'}>{nomesProcessos[c.processo||'']||'Sem processo'}</Selo><small>{lerEvidencia(c).codigo||'Sem código de origem'}</small></div><ChevronRight size={16}/></a>)}</div>
   {ativos.length>8&&<nav aria-label="Páginas de próximos passos"><button className="botao secundario" disabled={indice===0} onClick={()=>setPagina(indice-1)}>Anterior</button> <span>{indice+1} de {Math.ceil(ativos.length/8)}</span> <button className="botao secundario" disabled={(indice+1)*8>=ativos.length} onClick={()=>setPagina(indice+1)}>Próxima</button></nav>}
   {!lista.length&&<div className="vazio-trabalho"><Inbox size={22}/><h3>Nenhuma candidatura em aberto</h3><p>As candidaturas concluídas pelo AgenteLocal aparecem aqui após a sincronização.</p><a className="botao secundario" href="#/candidaturas">Abrir candidaturas</a></div>}
  </section><section className="bloco-trabalho"><header className="secao-trabalho"><div><h2>Para revisar</h2><p>Informações que dependem de uma conferência sua.</p></div></header><div className="revisoes-rotina">
   <a href="#/candidaturas?estado=aguardando"><Inbox size={18}/><div><strong>Próximas ações</strong><span>{aguardando.length?`${aguardando.length} candidaturas aguardam um retorno.`:'Nenhuma candidatura aguardando retorno.'}</span></div><ChevronRight size={16}/></a>
   <a href="#/mensagens?classe=ambigua"><Mail size={18}/><div><strong>Mensagens por e-mail</strong><span>{mensagens.length?`${mensagens.length} mensagens aguardam classificação.`:'Nenhuma mensagem aguardando classificação.'}</span></div><ChevronRight size={16}/></a>
  </div></section><div className="nota-fluxo"><span className="ponto-conexao"/><p>AgenteLocal realiza as candidaturas. Você acompanha os retornos e os próximos passos aqui.</p><a href="#/estrategia">Consultar resultados<ArrowRight size={14}/></a></div>
 </div><aside className="rotina-agenda"><header className="secao-trabalho"><div><h2>Na agenda</h2><p>Horários de São Paulo</p></div><a className="botao-icone" href="#/agenda" aria-label="Abrir agenda"><CalendarDays size={18}/></a></header>
  {proximos.length?<ol className="agenda-rotina">{proximos.slice(0,4).map(a=><li key={a.id}><time dateTime={a.inicio}><strong>{diaPaulista(a.inicio)===hoje?'Hoje':dataHumana(a.inicio)}</strong><span>{horaHumana(a.inicio)}</span></time><a href={'#/agenda?evento='+a.id}>{a.titulo}<ChevronRight size={14}/></a></li>)}</ol>:<div className="vazio-agenda"><CalendarDays size={24}/><h3>Nenhum compromisso futuro</h3><p>Crie um compromisso na agenda e escolha a candidatura para manter o vínculo com o processo.</p><a className="botao-texto" href="#/candidaturas">Escolher candidatura<ArrowRight size={14}/></a></div>}
  <a className="botao secundario agenda-abrir" href="#/agenda?evento=novo"><Plus size={16}/>Novo compromisso</a><section className="agenda-historico"><h3>Histórico da agenda</h3><p>Compromissos anteriores continuam disponíveis no calendário. Agendamento e entrevista realizada são registros diferentes.</p><a className="botao-texto" href="#/agenda">Abrir calendário<ArrowRight size={14}/></a></section>
 </aside></div></div>;
}
