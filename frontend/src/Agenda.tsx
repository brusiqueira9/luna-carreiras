import {useRef,useState,type FormEvent} from 'react';
import {Plus,ChevronLeft,ChevronRight,CalendarDays,Clock3,Bell,Trash2,Check} from 'lucide-react';
import type {AgendaItem,PainelInicial} from './tipos';
import type {Filtros} from './navegacao';
import {CampoDados,PainelLateral,Selo,Vazio} from './componentes/Interface';
import {dataHumana,diaPaulista,diaValido,horaHumana} from './dados';
import {obterJson,prefixoAplicacao} from './cliente';
import {usarComandoPendente} from './usarComandoPendente';

export const formatarData=(valor:string)=>dataHumana(valor,true);
function entradaLocal(valor:string){const d=new Date(valor);return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);}
function FormularioAgenda({item,dia,candidaturas,fechar,atualizar,candidaturaInicial}:{item?:AgendaItem;dia:string;candidaturas:PainelInicial['candidaturas'];fechar:()=>void;atualizar:()=>Promise<void>;candidaturaInicial?:string}){
  const formulario=useRef<HTMLFormElement>(null);
  const [erro,setErro]=useState(''),[cancelando,setCancelando]=useState(false),[candidatura,setCandidatura]=useState(item?.candidatura_id||candidaturaInicial||''),[tipo,setTipo]=useState(item?.detalhes_entrevista?.tipo_compromisso||((item?.candidatura_id||candidaturaInicial)?'entrevista':'outro'));
  const comando=usarComandoPendente('luna-carreiras.agenda.comando.v1.'+(item?.id||'novo'),async p=>{
    const leitura=await obterJson<{itens:AgendaItem[]}>(prefixoAplicacao()+'/api/agenda');
    if(p.resultado?.id&&!leitura.itens.some(a=>a.id===p.resultado!.id))throw new Error('Registro não disponível na leitura.');
    formulario.current?.reset();await atualizar();fechar();
  });
  const ocupado=comando.ocupado;
  async function enviar(evento:FormEvent<HTMLFormElement>){
    evento.preventDefault();const valores=new FormData(evento.currentTarget);
    const inicio=new Date(String(valores.get('inicio'))),fim=new Date(String(valores.get('fim')));
    if(!Number.isFinite(inicio.getTime())||!Number.isFinite(fim.getTime())||fim<=inicio){setErro('O fim precisa ser posterior ao início.');return;}
    setErro('');
    const corpo={id:item?.id,titulo:valores.get('titulo'),inicio:inicio.toISOString(),fim:fim.toISOString()};
    try{if(candidatura){const d=await obterJson<{revisao:number}>(prefixoAplicacao()+'/api/acompanhamento?candidatura_id='+encodeURIComponent(candidatura));await comando.salvar('acompanhamento/entrevista',{...corpo,candidatura_id:candidatura,revisao:d.revisao,tipo_compromisso:tipo});}
    else await comando.salvar('agenda',corpo);}catch{setErro('Não foi possível consultar a candidatura. Confira a conexão e tente novamente.');}
  }
  async function cancelar(){
    setErro('');try{if(item?.candidatura_id){const d=await obterJson<{revisao:number}>(prefixoAplicacao()+'/api/acompanhamento?candidatura_id='+encodeURIComponent(item.candidatura_id));await comando.salvar('acompanhamento/entrevista',{id:item.id,acao:'cancelar',candidatura_id:item.candidatura_id,revisao:d.revisao});}
    else await comando.salvar('agenda',{id:item!.id,acao:'cancelar'});}catch{setErro('Não foi possível consultar o compromisso. Tente novamente.');}
  }
  if(item?.situacao==='realizado')return <PainelLateral titulo={item.titulo} fechar={fechar}><Selo tom="sucesso">Realizada</Selo><p>{item.empresa} · {item.vaga}</p><p>{dataHumana(item.inicio,true)} até {dataHumana(item.fim,true)}</p>{item.candidatura_id&&<a className="botao primario" href={'#/candidaturas?selecionado='+encodeURIComponent(item.candidatura_id)}>Consultar realização e feedback</a>}</PainelLateral>;
  return <PainelLateral titulo={item?'Editar compromisso':'Novo compromisso'} subtitulo="Agenda interna" fechar={()=>{if(!ocupado)fechar();}}>
    <div className="nota-contexto"><CalendarDays size={18}/><p>Este registro é interno. Nenhuma confirmação é enviada a recrutadores ou calendários externos.</p></div>
    {(erro||comando.erro)&&<div role="alert" className="aviso erro">{erro||comando.erro}</div>}{comando.pedido&&<div className="aviso alerta" role="status"><p>{comando.pedido.aceito?'O compromisso foi registrado; retome a consulta.':'Há uma tentativa aguardando confirmação. Retome antes de criar outro compromisso.'}</p><button className="botao secundario" disabled={ocupado} onClick={()=>void comando.recuperar()}>Conferir compromisso</button></div>}
    {!cancelando?<><form ref={formulario} onSubmit={enviar} onReset={()=>{setCandidatura(item?.candidatura_id||candidaturaInicial||'');setTipo(item?.detalhes_entrevista?.tipo_compromisso||((item?.candidatura_id||candidaturaInicial)?'entrevista':'outro'));}} aria-label="Compromisso" className="formulario-agenda"><fieldset disabled={ocupado||!!comando.pedido} style={{border:0,padding:0,margin:0,display:'grid',gap:16,minWidth:0}}>
      <label className="campo-formulario">Candidatura vinculada<select value={candidatura} disabled={!!item} onChange={e=>setCandidatura(e.target.value)}><option value="">Sem vínculo com candidatura</option>{candidaturas.map(c=><option key={c.id} value={c.id}>{c.empresa} · {c.vaga} · {c.id.slice(0,8)}</option>)}</select></label>
      {candidatura&&<><label className="campo-formulario">Tipo de compromisso<select value={tipo} onChange={e=>setTipo(e.target.value)}><option value="entrevista">Entrevista</option><option value="teste">Teste / avaliação</option><option value="prazo">Prazo de entrega</option><option value="outro">Outro compromisso</option></select></label><p className="texto-secundario">Este compromisso aparecerá no acompanhamento da candidatura escolhida.</p></>}
      <label className="campo-formulario">Título<input autoComplete="off" name="titulo" maxLength={200} required defaultValue={item?.titulo} placeholder="Ex.: entrevista ou prazo de retorno"/></label>
      <label className="campo-formulario">Início<input name="inicio" type="datetime-local" required defaultValue={item?entradaLocal(item.inicio):dia+'T09:00'}/></label>
      <label className="campo-formulario">Fim<input name="fim" type="datetime-local" required defaultValue={item?entradaLocal(item.fim):dia+'T10:00'}/></label>
      <p className="texto-secundario">Os campos seguem o fuso do dispositivo. A agenda exibe horários de São Paulo.</p>
      <section className="configuracao-lembretes"><h3><Bell size={16}/>Lembretes no painel</h3><div className="selos"><Selo>24 horas antes</Selo><Selo>2 horas antes</Selo><Selo>30 min antes</Selo></div><p>Reagendar recalcula os lembretes. Os avisos dependem do HomeLab ligado.</p></section>
      <div className="acoes"><button type="button" className="botao secundario" disabled={ocupado} data-fechar-painel>Voltar</button><button className="botao primario" disabled={ocupado} type="submit"><Check size={16}/>{ocupado?'Salvando…':item?'Salvar alterações':'Criar compromisso'}</button></div>
    </fieldset></form>{item&&<button className="botao-texto texto-erro" disabled={ocupado} onClick={()=>setCancelando(true)}><Trash2 size={16}/>Cancelar compromisso</button>}</>:<section className="confirmacao"><h3>Cancelar este compromisso?</h3><p>{item?.titulo}</p><p>Os lembretes também serão cancelados. O registro permanece no histórico.</p><div className="acoes"><button className="botao secundario" disabled={ocupado} onClick={()=>setCancelando(false)}>Manter compromisso</button><button className="botao perigo" disabled={ocupado} onClick={()=>void cancelar()}>{ocupado?'Cancelando…':'Confirmar cancelamento'}</button></div></section>}
  </PainelLateral>;
}

export function Agenda({dados,navegacao,atualizar}:{dados:PainelInicial;navegacao:Filtros;atualizar:()=>Promise<void>}){
  const {filtros,alterar}=navegacao;
  const hoje=diaPaulista(new Date());
  const parametroData=filtros.get('data');
  const referencia=diaValido(parametroData)?parametroData:hoje;
  const data=new Date(referencia+'T12:00:00');
  const semanal=filtros.get('ver')==='semana';
  const primeiro=semanal?new Date(data.getFullYear(),data.getMonth(),data.getDate()-(data.getDay()+6)%7,12):new Date(data.getFullYear(),data.getMonth(),1,12);
  if(!semanal)primeiro.setDate(1-(primeiro.getDay()+6)%7);
  const dias=Array.from({length:semanal?7:42},(_,i)=>{const d=new Date(primeiro);d.setDate(d.getDate()+i);return d;});
  const itens=dados.agenda.filter(a=>a.situacao!=='cancelado').sort((a,b)=>a.inicio.localeCompare(b.inicio));
  const evento=dados.agenda.find(a=>a.id===filtros.get('evento'));
  const novo=filtros.get('evento')==='novo';
  const parametroDia=filtros.get('dia');
  const dia=diaValido(parametroDia)?parametroDia:hoje;
  const futuros=itens.filter(a=>a.situacao!=='realizado'&&new Date(a.fim).getTime()>=Date.now());
  const lista=filtros.get('dia')?itens.filter(a=>diaPaulista(a.inicio)===dia):futuros.slice(0,8);
  function mover(delta:number){
    const d=new Date(data);
    if(semanal)d.setDate(d.getDate()+delta*7);else{d.setDate(1);d.setMonth(d.getMonth()+delta);}
    alterar('data',diaPaulista(d));alterar('dia','');
  }
  return <>
    <div className="barra-agenda"><div className="navegacao-calendario"><button className="botao-icone" aria-label={semanal?'Semana anterior':'Mês anterior'} onClick={()=>mover(-1)}><ChevronLeft size={18}/></button><h2>{data.toLocaleDateString('pt-BR',{month:'long',year:'numeric'})}</h2><button className="botao-icone" aria-label={semanal?'Próxima semana':'Próximo mês'} onClick={()=>mover(1)}><ChevronRight size={18}/></button><button className="botao secundario pequeno" onClick={()=>{alterar('data',hoje);alterar('dia',hoje);}}>Hoje</button></div><div className="acoes"><div className="alternador"><button className={!semanal?'selecionado':''} aria-pressed={!semanal} onClick={()=>alterar('ver','mes')}>Mês</button><button className={semanal?'selecionado':''} aria-pressed={semanal} onClick={()=>alterar('ver','semana')}>Semana</button></div><button className="botao primario" onClick={()=>alterar('evento','novo')}><Plus size={17}/>Novo compromisso</button></div></div>
    <div className="grade-agenda"><section className={'superficie calendario '+(semanal?'calendario-semana':'')} aria-label={semanal?'Calendário semanal':'Calendário mensal'}>
      <div className="dias-semana">{['Seg','Ter','Qua','Qui','Sex','Sáb','Dom'].map(d=><span key={d}>{d}</span>)}</div>
      <div className="grade-calendario">{dias.map(d=>{const chave=diaPaulista(d);const eventos=itens.filter(a=>diaPaulista(a.inicio)===chave);return <div className={'celula-dia '+(d.getMonth()!==data.getMonth()&&!semanal?'outro-mes ':'')+(chave===hoje?'hoje ':'')+(filtros.get('dia')===chave?'dia-selecionado':'')} key={chave}><button className="numero-dia" aria-label={`Eventos de ${dataHumana(chave)}`} aria-pressed={filtros.get('dia')===chave} onClick={()=>alterar('dia',chave)}><span className="nome-dia-movel">{d.toLocaleDateString('pt-BR',{weekday:'short'})} </span>{d.getDate()}</button><div className="eventos-dia">{eventos.slice(0,semanal?8:2).map(a=><button className="evento-calendario" key={a.id} aria-label={`${a.titulo} · ${dataHumana(a.inicio,true)}`} onClick={()=>alterar('evento',a.id)}><span>{horaHumana(a.inicio)}</span><strong>{a.titulo}{a.situacao==='realizado'?' · realizada':''}</strong></button>)}{eventos.length>(semanal?8:2)&&<button className="mais-eventos" onClick={()=>alterar('dia',chave)}>+{eventos.length-(semanal?8:2)} eventos</button>}</div></div>;})}</div>
    </section>
    <aside className="superficie proximos-eventos"><header className="titulo-secao"><div><h2>{filtros.get('dia')?dataHumana(dia):'Próximos eventos'}</h2><p>Agenda interna · São Paulo</p></div></header>
      {!lista.length?<Vazio titulo="Nenhum evento por aqui" descricao="Reserve um horário ou escolha outro dia no calendário."/>:<ul className="lista-eventos">{lista.map(a=><li key={a.id}><span className="icone-atividade"><CalendarDays size={17}/></span><div><button className="botao-titulo" onClick={()=>alterar('evento',a.id)}>{a.titulo}</button><p><Clock3 size={13}/>{dataHumana(a.inicio,true)}</p><Selo>{a.situacao==='realizado'?'Realizada':a.candidatura_id?({entrevista:'Entrevista',teste:'Teste',prazo:'Prazo',outro:'Compromisso'}[a.detalhes_entrevista?.tipo_compromisso||'entrevista']||'Compromisso'):'Agenda local'}</Selo>{a.candidatura_id&&<a className="botao-texto" href={'#/candidaturas?selecionado='+encodeURIComponent(a.candidatura_id)}>Abrir candidatura</a>}<button className="botao-texto" onClick={()=>{alterar('data',diaPaulista(a.inicio));alterar('dia',diaPaulista(a.inicio));}}>Ver no calendário</button></div></li>)}</ul>}
      {dados.lembretes.length>0&&<section className="lista-lembretes"><h3><Bell size={16}/>Lembretes disponíveis</h3>{dados.lembretes.map(l=><p key={l.id}>{l.titulo}<small>{l.antecedencia_minutos} min de antecedência</small></p>)}</section>}
    </aside></div>
    {(evento||novo)&&<FormularioAgenda key={evento?.id||'novo'} item={evento} dia={dia} candidaturas={dados.candidaturas} candidaturaInicial={filtros.get('candidatura')||''} atualizar={atualizar} fechar={()=>alterar('evento','')}/>} 
  </>;
}

