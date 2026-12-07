import {useEffect,useState,type FormEvent} from 'react';
import {ArrowUpRight,ChevronDown,Filter,RefreshCw} from 'lucide-react';
import {prefixoAplicacao} from '../cliente';
import {dataHumana} from '../dados';
import {Paginacao,Vazio} from '../componentes/Interface';
import type {Filtros} from '../navegacao';
import type {Analise,Dimensao,Medida} from './tipos';
import './estilos.css';

const dimensoes:Dimensao[]=['canal','fonte','familia','regiao','modalidade'];
const nomes:Record<Dimensao,string>={fonte:'Fonte de descoberta',canal:'Canal de envio',familia:'Família profissional',regiao:'Local declarado',modalidade:'Modalidade'};
const classificacoes:Record<string,string>={profissional_confirmada:'Envio profissional comprovado',envio_a_confirmar:'Negativa histórica — envio não localizado',demonstracao:'Registro separado',nao_classificado:'Classificação pendente',conflito:'Conflito de origem'};
const resultados:Record<string,string>={aguardando_retorno:'Aguardando retorno',em_etapa:'Em etapa',negativa:'Negativa',encerramento_administrativo:'Encerramento administrativo',congelada:'Processo congelado',contratada:'Contratação confirmada',desistencia:'Desistência',a_confirmar:'Resultado a confirmar'};
const eventosRotulos:Record<string,string>={contato_humano:'Contato humano',entrevista:'Entrevista',proposta:'Proposta'};
const situacoesEventos:Record<string,string>={confirmado:'Confirmado por evidência',nao_ocorreu:'Não ocorreu, conforme registro',desconhecido:'Não informado',conflito:'Evidências divergentes'};
const percentual=(valor:number)=>new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(valor)+'%';

function LeituraMedida({medida}:{medida:Medida}){
 if(!medida.denominador)return <span>Sem base de envios</span>;
 if(medida.percentual!==null)return <span>{percentual(medida.percentual)} · {medida.confirmados}/{medida.denominador} envios</span>;
 return <span>{medida.confirmados>0?`Aprox. ${percentual(medida.percentual_minimo_observado!)} como mínimo observado · `:''}{medida.desconhecidos} resultados não informados</span>;
}

export default function Estrategia({navegacao,atualizado}:{navegacao:Filtros;atualizado:string}){
 const consulta=navegacao.filtros.toString();
 const [dados,setDados]=useState<Analise|null>(null),[erro,setErro]=useState(''),[carregando,setCarregando]=useState(true),[revisao,setRevisao]=useState(0);
 const [campos,setCampos]=useState<Record<string,string>>(()=>Object.fromEntries(navegacao.filtros));
 const [dimensao,setDimensao]=useState<Dimensao>('canal');
 const [mostrarGrupos,setMostrarGrupos]=useState(false);
 useEffect(()=>setMostrarGrupos(false),[dimensao,consulta]);
 useEffect(()=>setCampos(Object.fromEntries(new URLSearchParams(consulta))),[consulta]);
 useEffect(()=>{
  let ativo=true;const controle=new AbortController();setCarregando(true);setErro('');
  fetch(`${prefixoAplicacao()}/api/estrategia${consulta?'?'+consulta:''}`,{headers:{Accept:'application/json'},cache:'no-store',signal:AbortSignal.any([controle.signal,AbortSignal.timeout(15000)])})
   .then(async resposta=>{if(!resposta.ok)throw new Error(resposta.status===400?'Confira as datas e os recortes escolhidos.':'Não foi possível consultar a estratégia. Confira a conexão com o HomeLab.');return await resposta.json() as Analise;})
   .then(novos=>{if(ativo)setDados(novos);})
   .catch((falha:unknown)=>{if(ativo)setErro(falha instanceof Error&&falha.message==='Confira as datas e os recortes escolhidos.'?falha.message:'Não foi possível consultar a estratégia. Confira a conexão com o HomeLab.');})
   .finally(()=>{if(ativo)setCarregando(false);});
  return()=>{ativo=false;controle.abort();};
 },[consulta,atualizado,revisao]);
 function aplicar(evento:FormEvent){evento.preventDefault();const p=new URLSearchParams();for(const k of ['de','ate',...dimensoes])if(campos[k])p.set(k,campos[k]);window.location.hash='#/estrategia'+(p.size?'?'+p.toString():'');}
 function campo(chave:string,valor:string){setCampos(anteriores=>({...anteriores,[chave]:valor}));}
 function recorte(valor:string){const p=new URLSearchParams(consulta);p.set(dimensao,valor);p.delete('pagina');return '#/estrategia?'+p.toString();}
 const baseAtual=dados&&!carregando&&!erro;
 return <div className="estrategia-area" aria-busy={carregando}>
  <form className="estrategia-filtros" onSubmit={aplicar} aria-label="Recortar análise">
   <div className="estrategia-filtros-principais">
    <label>Enviadas a partir de<input type="date" value={campos.de||''} max={campos.ate||undefined} onChange={e=>campo('de',e.target.value)}/></label>
    <label>Enviadas até<input type="date" value={campos.ate||''} min={campos.de||undefined} onChange={e=>campo('ate',e.target.value)}/></label>
    {(['canal','fonte'] as Dimensao[]).map(d=><label key={d}>{nomes[d]}<select value={campos[d]||''} onChange={e=>campo(d,e.target.value)}><option value="">Todos</option>{dados?.opcoes[d].map(v=><option key={v}>{v}</option>)}</select></label>)}
   </div>
   <div className="estrategia-acoes-filtros"><details><summary>Mais recortes</summary><div className="estrategia-filtros-extra">{(['familia','regiao','modalidade'] as Dimensao[]).map(d=><label key={d}>{nomes[d]}<select value={campos[d]||''} onChange={e=>campo(d,e.target.value)}><option value="">Todos</option>{dados?.opcoes[d].map(v=><option key={v}>{v}</option>)}</select></label>)}</div></details><div className="estrategia-botoes"><button className="botao primario" disabled={carregando}><Filter size={15} aria-hidden="true"/>Aplicar recorte</button><a className="botao-texto" href="#/estrategia" onClick={()=>setCampos({})}>Limpar filtros</a><button type="button" className="botao-icone" aria-label="Atualizar estratégia" disabled={carregando} onClick={()=>setRevisao(v=>v+1)}><RefreshCw size={16}/></button></div></div>
  </form>
  {erro&&<div role="alert" className="aviso erro">{erro} {dados&&'A análise anterior está abaixo; ela não corresponde necessariamente ao recorte atual.'}<button className="botao-texto" onClick={()=>setRevisao(v=>v+1)}>Tentar novamente</button></div>}
  {carregando&&<p role="status">Consultando a base completa e conferindo as evidências…</p>}
  {dados&&<div className={baseAtual?'estrategia-dados':'estrategia-dados estrategia-anterior'}>
   <div className="estrategia-contexto"><p><strong>{dados.funil.enviadas} envios profissionais comprovados</strong> · {dados.cobertura.por_classificacao.envio_a_confirmar||0} negativas históricas com envio original não localizado</p><small>Consulta {dataHumana(dados.consultado_em,true)}{!baseAtual?' · análise anterior':''}</small></div>
   {!!dados.cobertura.sem_data_excluidos_por_periodo&&<p className="estrategia-nota" role="status">{dados.cobertura.sem_data_excluidos_por_periodo} registros não têm data de envio comprovada e ficaram fora do período. A data de importação não foi usada no lugar dela.</p>}
   <div className="estrategia-abertura">
    <section className="estrategia-secao" aria-labelledby="funil-titulo"><h2 id="funil-titulo">Do envio ao retorno humano</h2><p>Cada fase precisa de uma evidência própria. Uma proposta não preenche as fases anteriores.</p>
     <ol className="estrategia-funil"><li><div><h3>Candidaturas enviadas</h3><p>Base profissional desta coorte</p></div><strong>{dados.funil.enviadas}<small>comprovadas</small></strong></li>{dados.funil.etapas.map(m=><li key={m.tipo}><div><h3>{m.rotulo}</h3><p><LeituraMedida medida={m}/></p></div><strong>{m.confirmados}<small>comprovados</small></strong></li>)}</ol>
     <p className="estrategia-nota">Não informado significa que falta evidência do resultado. Não equivale a uma resposta negativa nem a uma taxa de 0%.</p>
    </section>
    <section className="estrategia-secao estrategia-cobertura" aria-labelledby="cobertura-titulo"><h2 id="cobertura-titulo">O que entra na análise</h2><dl>{Object.entries(dados.cobertura.por_classificacao).map(([k,v])=><div key={k}><dt>{classificacoes[k]||k}</dt><dd>{v}</dd></div>)}</dl><details><summary>Conferir campos não informados</summary><dl>{dimensoes.map(d=><div key={d}><dt>{nomes[d]}</dt><dd>{dados.cobertura.campos_desconhecidos[d]}</dd></div>)}</dl><p>Contagem entre os {dados.funil.enviadas} envios da coorte. Canal de envio e fonte de descoberta são informações distintas.</p></details></section>
   </div>
   <section className="estrategia-secao" aria-labelledby="comparacao-titulo"><div className="estrategia-topo-secao"><div><h2 id="comparacao-titulo">Compare com contexto</h2><p>Contagens de eventos comprovados, dentro do mesmo período e recorte.</p></div><label>Agrupar por<select value={dimensao} onChange={e=>setDimensao(e.target.value as Dimensao)}>{dimensoes.map(d=><option key={d} value={d}>{nomes[d]}</option>)}</select></label></div>
    {dados.comparacoes[dimensao].length?<div className="estrategia-tabela" role="region" aria-label={'Comparação por '+nomes[dimensao]} tabIndex={0}><table><thead><tr><th scope="col">{nomes[dimensao]}</th><th scope="col">Envios</th><th scope="col">Contatos humanos</th><th scope="col">Entrevistas</th><th scope="col">Propostas</th></tr></thead><tbody>{dados.comparacoes[dimensao].slice(0,mostrarGrupos?undefined:6).map(g=><tr key={g.nome}><th scope="row"><a href={recorte(g.nome)}>{g.nome}<ArrowUpRight size={13} aria-hidden="true"/></a></th><td>{g.enviadas}</td>{g.etapas.map(m=><td key={m.tipo}><strong>{m.confirmados}</strong><small>{m.desconhecidos?`${m.desconhecidos} não informados`:`${percentual(m.percentual!)} · base ${m.denominador}`}</small></td>)}</tr>)}</tbody></table></div>:<Vazio titulo="Sem envios comprovados neste recorte" descricao="Amplie o período ou limpe os filtros. Os registros sem comprovação continuam disponíveis abaixo."/>}
   </section>
   {dados.comparacoes[dimensao].length>6&&<button className="botao-texto" onClick={()=>setMostrarGrupos(v=>!v)}>{mostrarGrupos?'Mostrar menos':'Mostrar todos os grupos ('+dados.comparacoes[dimensao].length+')'}</button>}
   <section className="estrategia-secao" aria-labelledby="desfechos-titulo"><h2 id="desfechos-titulo">Situação dos processos</h2><p>Estados registrados entre os envios da coorte. A ausência de retorno permanece separada de negativa.</p><dl className="estrategia-desfechos">{Object.entries(dados.funil.desfechos).map(([k,v])=><div key={k}><dt>{resultados[k]||k}</dt><dd>{v}</dd></div>)}</dl>{!Object.keys(dados.funil.desfechos).length&&<p>Nenhum processo elegível neste recorte.</p>}</section>
   <section className="estrategia-secao" aria-labelledby="orientacoes-titulo"><h2 id="orientacoes-titulo">Próximas decisões</h2><p>Orientações para sua revisão. Nenhuma fonte, palavra-chave ou rotina é alterada por esta análise.</p><div className="estrategia-orientacoes">{dados.recomendacoes.map(r=><article key={r.titulo}><h3>{r.titulo}</h3><p>{r.fundamento}</p><p>{r.acao}</p></article>)}</div></section>
   <details className="estrategia-secao estrategia-auditoria"><summary>Conferir os registros e suas evidências</summary><h2 id="registros-titulo">Confira os registros</h2><p>Incluídos e excluídos, com o motivo e a referência usada. {dados.registros.total} registros neste recorte.</p>
    <div className="estrategia-registros">{dados.registros.itens.map(r=><details key={r.id}><summary><span className="estrategia-resumo-registro"><ChevronDown size={16} aria-hidden="true"/><span><strong>{r.codigo} · {r.empresa}</strong><small>{r.vaga}</small></span></span><span>{classificacoes[r.classificacao]||r.classificacao}</span></summary><div className="estrategia-origem"><p>{r.motivo}</p><dl><div><dt>Envio</dt><dd>{r.data_envio?dataHumana(r.data_envio):'Data não informada'}</dd></div>{dimensoes.map(d=><div key={d}><dt>{nomes[d]}</dt><dd>{r[d]}{r.proveniencias?.[d]&&<small>{r.proveniencias[d]!.natureza} · {r.proveniencias[d]!.origem}<br/>Registro {r.proveniencias[d]!.id} · versão {r.proveniencias[d]!.versao}</small>}</dd></div>)}</dl>{r.referencia?<p>{r.referencia.tipo}<small>Registro {r.referencia.id} · versão {r.referencia.versao}</small></p>:<p>Referência estruturada indisponível. O registro não ganhou comprovação por inferência.</p>}<h4>Fatos que sustentam o funil</h4><dl className="estrategia-fatos">{Object.entries(r.eventos).map(([tipo,fato])=><div key={tipo}><dt>{eventosRotulos[tipo]||tipo}</dt><dd><strong>{situacoesEventos[fato.situacao]||'Não informado'}</strong>{fato.natureza&&<small>{fato.natureza}</small>}<small>{fato.data?'Data: '+dataHumana(fato.data):'Data não informada'}</small><small>{fato.origem?'Origem: '+fato.origem:'Origem não informada'}</small>{fato.referencia&&<small>Registro {fato.referencia.id} · versão {fato.referencia.versao}</small>}</dd></div>)}</dl><a className="botao-texto" href={'#/candidaturas?selecionado='+encodeURIComponent(r.id)}>Abrir candidatura<ArrowUpRight size={14}/></a></div></details>)}</div>
    {!dados.registros.total&&<p>Nenhum registro corresponde aos filtros.</p>}<Paginacao total={dados.registros.total} pagina={dados.registros.pagina} alterar={v=>navegacao.alterar('pagina',String(v))}/>
   </details>
   <details className="estrategia-metodo"><summary>Como interpretar os números</summary><ul>{dados.limites.map(l=><li key={l}>{l}</li>)}</ul><p>{dados.politica}. A revisão a cada 20 candidaturas novas é uma referência de análise, não uma meta de volume.</p></details>
  </div>}
 </div>;
}
