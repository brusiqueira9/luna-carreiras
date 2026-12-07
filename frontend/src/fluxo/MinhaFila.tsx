import {useEffect,useState} from 'react';
import {ArrowRight,Search,CalendarDays} from 'lucide-react';
import type {Filtros} from '../navegacao';
import type {PainelInicial} from '../tipos';
import {Busca,Selo} from '../componentes/Interface';
import {normalizar,dataPublicacao,type Oportunidade} from '../inteligencia/dados';
import {usarCarreira,enderecoVaga,materialRecente,type Etapa} from './dados';
import {dataHumana} from '../dados';
import {Pesquisa} from '../busca/Pesquisa';

export function MinhaFila({navegacao:n,dados}:{navegacao:Filtros;dados:PainelInicial}){
 const ensaio=n.filtros.get('ensaio')||'',c=usarCarreira(ensaio);
 const [mostrarFiltros,setMostrarFiltros]=useState(false);
 useEffect(()=>{try{sessionStorage.setItem('luna-carreiras.fila.'+(ensaio||'pessoal'),n.endereco);}catch{}},[n.endereco,ensaio]);
 const termo=normalizar(n.filtros.get('busca')||'');
 const todas=c.itens.filter(o=>!termo||normalizar(o.titulo+' '+o.empresa+' '+o.cidade).includes(termo));
 const elegiveis=todas.filter(o=>o.selecao_nacional?.elegivel===true);
 const ativas=elegiveis.filter(o=>o.estado==='acessivel'&&o.curadoria!=='arquivada');
 const revisar=(o:Oportunidade)=>o.curadoria==='priorizada'&&materialRecente(c.materiais,o.id,'curriculo')?.situacao==='revisao_humana'&&!(c.ensaio?.oportunidade_id===o.id&&c.ensaio.material_revisado);
 const grupos=[{id:'decidir',titulo:'Precisa da minha decisão',vazio:'Quando a Luna encontrar outra vaga, ela aparecerá aqui.',itens:ativas.filter(o=>o.curadoria==='nova'||o.curadoria==='revisar'),acao:'Analisar vaga',etapa:'analise'},
  {id:'interesse',titulo:'Tenho interesse',vazio:'As vagas que você escolher ficam aqui, com o próximo passo à mão.',itens:ativas.filter(o=>o.curadoria==='priorizada'&&!revisar(o)),acao:'Continuar preparação',etapa:undefined},
  {id:'revisao',titulo:'Material aguardando revisão',vazio:'Seus materiais prontos para revisar aparecerão aqui.',itens:ativas.filter(revisar),acao:'Revisar meu currículo',etapa:'curriculo'}];
 const descartadas=elegiveis.filter(o=>o.curadoria==='arquivada');
 const grupo=n.filtros.get('grupo')||'';
 function cartao(o:Oportunidade,acao:string,etapa?:Etapa){
  const lacunas=o.detalhes.impedimentos.length;
  const endereco=enderecoVaga(o.id,o.curadoria==='arquivada'||o.estado!=='acessivel'?'decisao':undefined,ensaio);
  const ultimaEtapa=new URLSearchParams(endereco.split('?')[1]).get('etapa');
  const rotulo=etapa&&ultimaEtapa!==etapa&&o.curadoria!=='arquivada'?'Continuar de onde parei':acao;
  return <article className="fila-item" key={o.id}><div><h3>{o.titulo}</h3><p>{o.empresa} · {o.cidade||'Localização a confirmar'}</p><small className="fila-contexto">Publicação: {dataPublicacao(o)}</small><span className="fila-contexto">{o.curadoria==='revisar'?'Você deixou para revisar depois':o.curadoria==='arquivada'?'Descartada por você':o.estado!=='acessivel'?'Prazo encerrado na origem':lacunas?'Há requisitos a conferir':'Há pontos de encaixe no seu histórico'}</span></div><a className="botao secundario" href={endereco}>{rotulo}<ArrowRight size={15}/></a></article>;
 }
 const proximos=dados.agenda.filter(a=>a.situacao!=='cancelado'&&new Date(a.fim).getTime()>Date.now()).sort((a,b)=>a.inicio.localeCompare(b.inicio)).slice(0,3);
 return <div className="fluxo-fila">{ensaio&&<div className="aviso alerta" role="status">Modo de teste. Suas decisões e materiais reais serão preservados.</div>}{c.erro&&<p role="alert" className="aviso erro">{c.erro}</p>}
  {!ensaio&&<Pesquisa atualizar={c.atualizar}/>}
  <p className="pesquisa-periodo">Somente vagas nacionais, publicadas nos últimos sete dias, com aderência mínima 65/100 e sem impedimentos. Seu histórico e materiais anteriores continuam preservados.</p>
  <div className="fila-introducao"><p>Veja o que merece sua atenção e escolha um próximo passo.</p><button className="botao-texto" aria-expanded={mostrarFiltros} onClick={()=>setMostrarFiltros(v=>!v)}><Search size={16}/>Encontrar na fila</button></div>
  {mostrarFiltros&&<div className="fila-filtros"><Busca valor={n.filtros.get('busca')||''} alterar={v=>n.alterar('busca',v)} placeholder="Empresa, cargo ou cidade…"/><label>Mostrar<select aria-label="Mostrar na fila" value={grupo} onChange={e=>n.alterar('grupo',e.target.value)}><option value="">Minha fila</option><option value="decidir">Decisões pendentes</option><option value="interesse">Interesse</option><option value="revisao">Materiais para revisar</option><option value="descartadas">Descartadas e encerradas</option></select></label></div>}
  {c.carregando?<p role="status">Organizando sua fila…</p>:grupo==='descartadas'?<section className="fila-grupo"><header><h2>Descartadas e encerradas</h2><span>{descartadas.length}</span></header>{descartadas.length?descartadas.map(o=>cartao(o,'Rever decisão','decisao')):<p className="fila-vazia">Nenhuma vaga neste recorte. Suas decisões podem ser revistas a qualquer momento.</p>}</section>:grupos.filter(g=>!grupo||g.id===grupo).map(g=><section key={g.id} className="fila-grupo" aria-label={g.titulo}><header><h2>{g.titulo}</h2>{g.itens.length>0&&<Selo>{g.itens.length}</Selo>}</header>{g.itens.length?g.itens.map(o=>cartao(o,g.acao,g.etapa as Etapa|undefined)):<p className="fila-vazia">{g.vazio}</p>}</section>)}
  {!grupo&&<section className="fila-grupo fila-agenda"><header><h2>Entrevistas e próximos passos</h2><a className="botao-texto" href="#/agenda"><CalendarDays size={16}/>Minha agenda</a></header>{proximos.length?proximos.map(a=><a className="fila-compromisso" key={a.id} href={'#/agenda?evento='+a.id}><time>{dataHumana(a.inicio,true)}</time><strong>{a.titulo}</strong><ArrowRight size={16}/></a>):<p className="fila-vazia">Nenhum horário futuro registrado. Você pode reservar uma preparação ou entrevista na sua agenda.</p>}</section>}
  <p className="fluxo-rodape">Seu interesse organiza a fila. Uma candidatura só entra no histórico quando for registrada como realizada.</p>
 </div>;
}
