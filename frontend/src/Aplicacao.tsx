import {lazy,Suspense,useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {Activity,ArrowUpRight,BriefcaseBusiness,CalendarDays,ChevronRight,FileText,GitBranch,Home,Inbox,Mail,Menu,NotebookPen,PanelLeftClose,PanelLeftOpen,RefreshCw,Search,ShieldCheck,X} from 'lucide-react';
import {carregarPainel} from './cliente';
import type {Area,PainelInicial} from './tipos';
import {areas,usarNavegacao} from './navegacao';
import {VisaoGeral} from './VisaoGeral';
import {Candidaturas} from './Candidaturas';
import {Agenda} from './Agenda';
import {dataHumana} from './dados';
import {separarOperacao} from './operacaoProfissional';
import {BuscaGlobal} from './componentes/BuscaGlobal';
const Terminal=lazy(()=>import('./Terminal').then(m=>({default:m.Terminal})));
const Processos=lazy(()=>import('./Processos').then(m=>({default:m.Processos})));
const Mensagens=lazy(()=>import('./Mensagens').then(m=>({default:m.Mensagens})));
const Revisoes=lazy(()=>import('./Revisoes').then(m=>({default:m.Revisoes})));
const Saude=lazy(()=>import('./Saude').then(m=>({default:m.Saude})));
const Preparacao=lazy(()=>import('./inteligencia/Preparacao').then(m=>({default:m.Preparacao})));
const Entrevista=lazy(()=>import('./entrevista/Entrevista').then(m=>({default:m.Entrevista})));
const Estrategia=lazy(()=>import('./estrategia/Estrategia'));

const entradas=[
 {area:'terminal',titulo:'Terminal',descricao:'PowerShell e AgenteLocal no seu computador.',Icone:PanelLeftOpen},
 {area:'visao-geral',titulo:'Hoje',descricao:'Retornos, entrevistas e próximos passos.',Icone:Home},
 {area:'candidaturas',titulo:'Candidaturas',descricao:'Histórico e acompanhamento de cada candidatura.',Icone:BriefcaseBusiness},
 {area:'agenda',titulo:'Agenda',descricao:'Entrevistas, preparação e compromissos.',Icone:CalendarDays},
 {area:'estrategia',titulo:'Resultados',descricao:'Envios, retornos e evolução dos processos.',Icone:GitBranch},
 {area:'entrevista',titulo:'Entrevista',descricao:'Preparação e apoio com base na sua experiência.',Icone:NotebookPen},
 {area:'mensagens',titulo:'Mensagens',descricao:'E-mails recebidos e vínculos com os processos.',Icone:Mail},
 {area:'processos',titulo:'Processos',descricao:'Etapas e histórico dos processos seletivos.',Icone:GitBranch},
 {area:'preparacao',titulo:'Dossiês',descricao:'Referências do Cérebro e preparação de entrevistas.',Icone:FileText},
 {area:'pendencias',titulo:'Revisões',descricao:'Confira associações e informações que precisam de contexto.',Icone:Inbox},
 {area:'saude',titulo:'Integrações',descricao:'Disponibilidade e atualização das fontes.',Icone:Activity},
] as const;
const principais:Area[]=['visao-geral','candidaturas','mensagens','agenda','estrategia'];
function contextosSalvos():Partial<Record<Area,string>>{try{const valor=JSON.parse(sessionStorage.getItem('luna-carreiras.ui.v4.contextos')||'{}') as Record<string,unknown>;return Object.fromEntries(Object.entries(valor).filter(([area,endereco])=>areas.includes(area as Area)&&typeof endereco==='string'&&endereco.startsWith('#/'+area)));}catch{return {};}}
export function Aplicacao(){
 const navegacao=usarNavegacao();
 const [originais,setDados]=useState<PainelInicial|null>(null),[erro,setErro]=useState('');
 const dados=useMemo(()=>originais?separarOperacao(originais):null,[originais]);
 const [carregando,setCarregando]=useState(true),[atualizado,setAtualizado]=useState('');
 const [recolhida,setRecolhida]=useState(()=>{try{return localStorage.getItem('luna-carreiras.ui.v3.recolhida')==='sim';}catch{return false;}});
 const [menuAberto,setMenuAberto]=useState(false);
 const [buscaAberta,setBuscaAberta]=useState(false);
 const requisicao=useRef(false),montado=useRef(true),menu=useRef<HTMLDialogElement>(null),titulo=useRef<HTMLHeadingElement>(null);
 const fontesRecebidas=useRef(new Set<string>());
 const contextos=useRef<Partial<Record<Area,string>>>(contextosSalvos());contextos.current[navegacao.area]=navegacao.endereco;
 const entrada=entradas.find(e=>e.area===navegacao.area)||entradas[0];
 const atualizar=useCallback(async()=>{
  if(requisicao.current)return;requisicao.current=true;setCarregando(true);
  try{const novos=await carregarPainel();if(montado.current){for(const rota of ['agenda','comunicacoes','pendencias','revisoes','operacao','saude','lembretes'])if(!novos.avisos.includes(rota))fontesRecebidas.current.add(rota);setDados(anteriores=>({...novos,
   resumo:novos.avisos.includes('painel/resumo')&&anteriores?anteriores.resumo:novos.resumo,
   agenda:novos.avisos.includes('agenda')&&anteriores?anteriores.agenda:novos.agenda,
   comunicacoes:novos.avisos.includes('comunicacoes')&&anteriores?anteriores.comunicacoes:novos.comunicacoes,
   pendencias:novos.avisos.includes('pendencias')&&anteriores?anteriores.pendencias:novos.pendencias,
   revisoes:novos.avisos.includes('revisoes')&&anteriores?anteriores.revisoes:novos.revisoes,
   operacao:novos.avisos.includes('operacao')&&anteriores?anteriores.operacao:novos.operacao,
   saude:novos.avisos.includes('saude')&&anteriores?anteriores.saude:novos.saude,
   lembretes:novos.avisos.includes('lembretes')&&anteriores?anteriores.lembretes:novos.lembretes,
   processos:novos.avisos.includes('processos-seletivos')&&anteriores?anteriores.processos:novos.processos,
   auditoria:novos.avisos.includes('auditoria')&&anteriores?anteriores.auditoria:novos.auditoria,
   tarefas:novos.avisos.includes('tarefas')&&anteriores?anteriores.tarefas:novos.tarefas}));setErro('');setAtualizado(new Date().toISOString());}}
  catch{if(montado.current)setErro('Não foi possível atualizar. Os últimos dados continuam visíveis. Confira o acesso ao HomeLab e tente novamente.');}
  finally{requisicao.current=false;if(montado.current)setCarregando(false);}
 },[]);
 useEffect(()=>{montado.current=true;void atualizar();const intervalo=setInterval(()=>{if(document.visibilityState==='visible')void atualizar();},30000);
  const visivel=()=>{if(document.visibilityState==='visible')void atualizar();};document.addEventListener('visibilitychange',visivel);
  return()=>{montado.current=false;clearInterval(intervalo);document.removeEventListener('visibilitychange',visivel);};},[atualizar]);
 useEffect(()=>{titulo.current?.focus({preventScroll:true});document.getElementById('conteudo')?.scrollTo({top:0});},[navegacao.area]);
 useEffect(()=>{try{sessionStorage.setItem('luna-carreiras.ui.v4.contextos',JSON.stringify(contextos.current));}catch{}},[navegacao.endereco]);
 useEffect(()=>{const buscar=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!document.querySelector('dialog[open]')){e.preventDefault();setBuscaAberta(true);}};window.addEventListener('keydown',buscar);return()=>window.removeEventListener('keydown',buscar);},[]);
 useEffect(()=>{if(menuAberto&&!menu.current?.open)menu.current?.showModal();else if(!menuAberto&&menu.current?.open)menu.current.close();},[menuAberto]);
 function recolher(){setRecolhida(v=>{try{localStorage.setItem('luna-carreiras.ui.v3.recolhida',!v?'sim':'nao');}catch{}return !v;});}
 function links(secundaria=false){
  const lista=secundaria?entradas.filter(e=>!principais.includes(e.area)):principais.map(area=>entradas.find(e=>e.area===area)!);
  return lista.map(({area,titulo:rotulo,Icone})=><a href={contextos.current[area]||'#/'+area} key={area} aria-current={navegacao.area===area?'page':undefined} title={rotulo} onClick={()=>setMenuAberto(false)}><Icone size={18} aria-hidden="true"/><span>{rotulo}</span>{area==='candidaturas'&&dados&&<small>{dados.candidaturas.length}</small>}</a>);
 }
 const navegacoes=<><nav aria-label="Navegação principal">{links()}</nav><div className="atalho-busca"><button onClick={()=>{setMenuAberto(false);setBuscaAberta(true);}}><Search size={14}/><span>Buscar candidatura</span><kbd>Ctrl K</kbd></button></div><details className="mais-navegacao" open><summary>Recursos<ChevronRight size={12}/></summary><nav aria-label="Histórico e ferramentas">{links(true)}</nav></details></>;
 let conteudo=null;
 if(dados){switch(navegacao.area){
  case 'terminal':conteudo=<Terminal/>;break;
  case 'entrevista':conteudo=<Entrevista/>;break;
  case 'estrategia':conteudo=<Estrategia navegacao={navegacao} atualizado={atualizado}/>;break;
  case 'candidaturas':conteudo=<Candidaturas dados={dados} navegacao={navegacao} atualizar={atualizar} atualizado={atualizado}/>;break;
  case 'processos':conteudo=<Processos dados={dados} navegacao={navegacao} atualizar={atualizar}/>;break;
  case 'mensagens':conteudo=<Mensagens dados={dados} navegacao={navegacao} atualizar={atualizar}/>;break;
  case 'pendencias':conteudo=<Revisoes dados={dados} navegacao={navegacao} atualizar={atualizar}/>;break;
  case 'agenda':conteudo=<Agenda dados={dados} navegacao={navegacao} atualizar={atualizar}/>;break;
  case 'saude':conteudo=<Saude dados={dados}/>;break;
  case 'preparacao':conteudo=<Preparacao navegacao={navegacao}/>;break;
  default:conteudo=<VisaoGeral dados={dados} atualizado={atualizado}/>;
 }}
 const fonteDaArea:Partial<Record<Area,string>>={agenda:'agenda',mensagens:'comunicacoes',pendencias:'revisoes',saude:'operacao'};
 const fonteNecessaria=fonteDaArea[navegacao.area];
 if(dados&&fonteNecessaria&&dados.avisos.includes(fonteNecessaria)&&!fontesRecebidas.current.has(fonteNecessaria))conteudo=<div className="estado-vazio"><h2>{entrada.titulo} indisponível</h2><p>Esta consulta falhou. Seus registros não foram removidos. Tente novamente para recuperar o conteúdo.</p><button className="botao secundario" onClick={()=>void atualizar()}>Tentar novamente</button></div>;
 const marca=<><img className="marca-sinal" src="/luna-carreiras/icone-luna.svg" alt=""/><span><strong>Luna Carreiras</strong></span></>;
 return <div className={'aplicacao '+(recolhida?'menu-recolhido':'')}>
  <a className="pular-conteudo" href="#conteudo" onClick={e=>{e.preventDefault();document.getElementById('conteudo')?.focus();}}>Pular para o conteúdo</a>
  <aside className="navegacao-lateral"><a className="marca" href="#/visao-geral" aria-label="Luna Carreiras, início">{marca}</a><div className="navegacoes">{navegacoes}</div><footer className="rodape-lateral"><a className="estado-acesso" href="#/saude"><ShieldCheck size={15}/><span>Acesso privado</span></a><button className="recolher-menu" onClick={recolher} aria-label={recolhida?'Expandir navegação':'Recolher navegação'}>{recolhida?<PanelLeftOpen size={17}/>:<PanelLeftClose size={17}/>}<span>Recolher</span></button></footer></aside>
  <div className="area-aplicacao"><header className="barra-superior"><div className="caminho-pagina"><button className="botao-icone abrir-menu" aria-label="Abrir navegação" aria-expanded={menuAberto} onClick={()=>setMenuAberto(true)}><Menu size={18}/></button><entrada.Icone size={15} aria-hidden="true"/><strong>{entrada.titulo}</strong><ChevronRight size={12}/><span>Acompanhamento</span></div><div className="acoes-topo"><span className="atualizacao-topo"><span className={'ponto-conexao '+(erro?'com-erro':'')}/>{atualizado?'Atualizado '+dataHumana(atualizado,true):'Consultando dados'}</span><button className="botao-icone" aria-label="Buscar na Luna" onClick={()=>{setMenuAberto(false);setBuscaAberta(true);}}><Search size={16}/></button><button className={'botao-icone '+(carregando?'atualizando':'')} aria-label="Atualizar dados" disabled={carregando} onClick={()=>void atualizar()}><RefreshCw size={15}/></button></div></header>
   <main id="conteudo" tabIndex={-1} className={'conteudo pagina-'+navegacao.area}><header className="cabecalho-pagina"><div><h1 ref={titulo} tabIndex={-1}>{entrada.titulo}</h1><p>{entrada.descricao}</p></div>{navegacao.area==='visao-geral'&&<time className="data-painel">{new Intl.DateTimeFormat('pt-BR',{timeZone:'America/Sao_Paulo',weekday:'long',day:'numeric',month:'long'}).format(new Date())}</time>}</header>
    {erro&&<div role="alert" className="aviso erro">{erro}<button className="botao-texto" onClick={()=>void atualizar()}>Tentar novamente</button></div>}
    {!!dados?.avisos.length&&<div role="status" className="aviso alerta">Algumas consultas não foram atualizadas. <a href="#/saude">Conferir integrações<ArrowUpRight size={13}/></a></div>}
    {!dados&&carregando?<div className="esqueleto" role="status" aria-label="Carregando dados"><span/><div><span/><span/><span/></div><span/></div>:!dados?<div className="estado-vazio"><h2>Dados indisponíveis</h2><p>Confira a conexão com o HomeLab e tente novamente.</p><button className="botao primario" onClick={()=>void atualizar()}>Recarregar dados</button></div>:<Suspense fallback={<p role="status" className="nota-operacao">Carregando…</p>}>{conteudo}</Suspense>}
   </main>
  </div><nav className="navegacao-movel" aria-label="Navegação móvel">{links()}</nav>{buscaAberta&&<BuscaGlobal candidaturas={dados?.candidaturas||[]} fechar={()=>setBuscaAberta(false)}/>}<dialog ref={menu} className="menu-movel" aria-label="Menu de navegação" onCancel={e=>{e.preventDefault();setMenuAberto(false);}}><header><a className="marca" href="#/visao-geral" onClick={()=>setMenuAberto(false)}>{marca}</a><button className="botao-icone" aria-label="Fechar navegação" onClick={()=>setMenuAberto(false)}><X size={20}/></button></header><div className="navegacoes">{navegacoes}</div></dialog>
 </div>;
}
