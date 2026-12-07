import {useState,type FormEvent} from 'react';
import {Search} from 'lucide-react';
import {usarDados,comandar} from '../inteligencia/dados';
import {dataHumana} from '../dados';
import './estilos.css';

type Configuracao={ativa:boolean;hora:number;fontes:string[];atualizado_em:string};
type FonteResumo={id:string;fonte:string;situacao:string;completa?:boolean;recentes?:number;ultima_valida_em?:string;proxima_consulta_em?:string;limite?:string;resultado_anterior?:{completa?:boolean}|null};
type Resultado={situacao:string;fontes?:FonteResumo[]};
type Execucao={tarefa_id:string;situacao_tarefa:string;criada_em:string;concluida_em?:string;prevista_em:string;resultado:Resultado|null};
type Estado={configuracao:Configuracao;catalogo:{id:string;nome:string;limite?:string}[];execucoes:Execucao[];ultima_concluida:Execucao|null;canais_prioritarios:{nome:string;situacao:string}[]};

function situacaoFonte(f:FonteResumo){
 if(f.situacao==='indisponivel'||f.situacao==='aguardando_intervalo')return (f.situacao==='indisponivel'?'Consulta não concluída. ':'Consulta anterior não concluiu; nova leitura aguarda o intervalo da fonte. ')+(f.ultima_valida_em?'Há leitura válida anterior registrada.':'Ainda sem leitura válida registrada.');
 if(f.situacao==='reutilizada')return f.ultima_valida_em&&f.resultado_anterior?'Leitura válida anterior aproveitada'+(f.resultado_anterior.completa===false?' · cobertura parcial':''):'Aguardando intervalo da fonte; ainda sem leitura válida registrada.';
 if(f.situacao==='sem_anuncio_estruturado')return 'Anúncio estruturado não identificado · cobertura parcial';
 return (f.completa===false?'Consulta parcial':'Consulta concluída')+(f.recentes!==undefined?` · ${f.recentes} anúncio(s) recente(s)`:'');
}

export function Pesquisa({atualizar}:{atualizar:()=>Promise<void>}){
 const consulta=usarDados<Estado>('busca'),d=consulta.dados;
 const [ocupado,setOcupado]=useState(false),[erro,setErro]=useState(''),[mensagem,setMensagem]=useState('');
 const [config,setConfig]=useState<Configuracao|null>(null);
 async function pesquisar(){setOcupado(true);setErro('');setMensagem('');try{
   const r=await comandar('descobrir',{});setMensagem(r.criada?'Pesquisa agendada. Você pode continuar usando a Luna.':'A pesquisa em andamento será aproveitada.');
   await consulta.atualizar();await atualizar();
 }catch{setErro('Não foi possível iniciar a pesquisa. Atualize e tente novamente.');}finally{setOcupado(false);}}
 async function salvar(e:FormEvent){e.preventDefault();if(!config)return;setOcupado(true);setErro('');setMensagem('');try{
   await comandar('busca/configurar',{ativa:config.ativa,hora:config.hora,fontes:config.fontes,revisao:config.atualizado_em});
   await consulta.atualizar();setConfig(null);setMensagem('Preferências de pesquisa salvas.');
 }catch{setErro('Não foi possível salvar. A configuração pode ter mudado em outra sessão. Atualize as preferências e tente novamente.');}finally{setOcupado(false);}}
 const atual=d?.execucoes[0],ultima=d?.ultima_concluida,r=atual?.resultado||ultima?.resultado;
 const pendente=atual&&['pendente','executando'].includes(atual.situacao_tarefa),executando=atual?.situacao_tarefa==='executando';
 const futura=!!pendente&&!executando&&new Date(atual!.prevista_em).getTime()>Date.now();
 const falhou=atual?.situacao_tarefa==='falha'||atual?.resultado?.situacao==='indisponivel';
 const rotulo=executando?'Pesquisando…':futura?'Agendada':pendente?'Na fila':falhou?'Tentar nova pesquisa':'Pesquisar agora';
 if(d&&!d.configuracao.fontes.length)return <section className="pesquisa-fila" aria-label="AgenteLocal e Luna Carreiras"><h2>Candidaturas no AgenteLocal, acompanhamento na Luna</h2><p>O AgenteLocal pesquisa nos canais autorizados e realiza as candidaturas com suas regras e Playwright. Após a confirmação e a conclusão do registro, a ponte sincroniza a candidatura com a Luna.</p><p>Aqui você atualiza etapas, registra negativas, mede conversão, marca entrevistas e acompanha agenda, retornos e feedback. A sincronização não sobrescreve essas atualizações.</p><p>Pesquisa no AgenteLocal: vagas nacionais, últimos sete dias, aderência mínima 65/100 e sem impedimentos. Seus cadastros e sessões continuam no AgenteLocal.</p><a className="botao secundario" href="#/candidaturas">Gerenciar candidaturas</a></section>;
 return <section className="pesquisa-fila" aria-label="Pesquisa de vagas">
  <div className="pesquisa-resumo"><div><h2>Pesquisa de vagas</h2>
   <p>{d?d.configuracao.ativa?`Busca diária a partir das ${d.configuracao.hora}h, até 23h, em São Paulo.`:'Busca diária pausada. Você pode agendar uma pesquisa manual.':'Consultando a rotina de pesquisa…'}</p>
   {(pendente||falhou)&&<p role="status">{executando?'Pesquisa em execução.':futura?`Pesquisa agendada para ${dataHumana(atual!.prevista_em,true)}, em São Paulo.`:pendente?'Pesquisa na fila, aguardando início.':'A última pesquisa não pôde ser concluída. Confira as fontes e tente uma nova pesquisa.'} {ultima?'O último resultado disponível continua abaixo.':''}</p>}
   <p>{ultima?`Último resultado disponível: ${dataHumana(ultima.concluida_em||ultima.criada_em,true)}. ${ultima.resultado?.situacao==='concluida'?'Fontes configuradas consultadas.':'Cobertura parcial; confira as fontes abaixo.'}`:'Ainda sem resultado válido registrado nesta rotina.'}</p>
  </div><button className="botao secundario" disabled={ocupado||!!pendente||!d} onClick={()=>void pesquisar()}><Search size={16}/>{rotulo}</button></div>
  <p>Brasil · publicação original nos últimos sete dias · aderência mínima 65/100 · sem impedimentos. Vagas internacionais, globais ou apenas LATAM não entram nesta seleção. Nenhuma pesquisa envia candidatura.</p>
  {d?.canais_prioritarios&&<p>Seus canais: {d.canais_prioritarios.map(c=>c.nome).join(', ')}. Conexões aos seus cadastros ainda pendentes; a busca atual não acessa suas contas. Remotive e Jobicy foram retirados da pesquisa.</p>}
  {(erro||consulta.erro)&&<p role="alert" className="aviso erro">{erro||consulta.erro}</p>}{mensagem&&<p role="status">{mensagem}</p>}
  <details><summary>Fontes e preferências da pesquisa</summary>
   <p>Fontes públicas complementares consultadas pela rotina; não substituem a conexão aos seus cadastros.</p>
   {r?.fontes&&<ul className="pesquisa-fontes">{r.fontes.filter(f=>d?.catalogo.some(c=>c.id===f.id)).map(f=><li key={f.id}><strong>{f.fonte}</strong><span>{situacaoFonte(f)}</span>{f.ultima_valida_em&&<small>Última leitura válida: {dataHumana(f.ultima_valida_em,true)}</small>}{f.proxima_consulta_em&&<small>Próxima consulta permitida: {dataHumana(f.proxima_consulta_em,true)}</small>}{f.limite&&<small>{f.limite}</small>}</li>)}</ul>}
   {d&&!config&&<button className="botao secundario" disabled={ocupado} onClick={()=>setConfig({...d.configuracao,fontes:[...d.configuracao.fontes]})}>Editar preferências</button>}
   {config&&<form className="pesquisa-config" onSubmit={e=>void salvar(e)}><fieldset disabled={ocupado}>
    <label className="pesquisa-escolha"><input type="checkbox" checked={config.ativa} onChange={e=>setConfig({...config,ativa:e.target.checked})}/>Ativar busca diária</label>
    <label>Buscar a partir de<select value={config.hora} onChange={e=>setConfig({...config,hora:Number(e.target.value)})}>{Array.from({length:9},(_,i)=>i+14).map(h=><option key={h} value={h}>{h}h · São Paulo</option>)}</select></label>
    <h3>Fontes incluídas</h3>{d?.catalogo.map(f=><label className="pesquisa-escolha" key={f.id}><input type="checkbox" checked={config.fontes.includes(f.id)} onChange={e=>setConfig({...config,fontes:e.target.checked?[...config.fontes,f.id]:config.fontes.filter(id=>id!==f.id)})}/><span>{f.nome}{f.limite&&<small>{f.limite}</small>}</span></label>)}
    <p>A rotina retoma na próxima janela disponível se o HomeLab estiver desligado. Não repete uma fila de dias atrasados. Fontes respeitam intervalos próprios; uma busca manual pode aproveitar a última consulta.</p>
    <div className="acoes"><button className="botao primario" disabled={!config.fontes.length}>Salvar preferências</button><button className="botao secundario" type="button" onClick={()=>setConfig(null)}>Cancelar</button><button className="botao-texto" type="button" onClick={async()=>{await consulta.atualizar();setConfig(null);}}>Atualizar preferências</button></div>
   </fieldset></form>}
  </details>
 </section>;
}
