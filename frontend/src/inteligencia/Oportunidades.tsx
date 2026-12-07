import {useState} from 'react';
import {ExternalLink,RefreshCw,Star} from 'lucide-react';
import type {Filtros} from '../navegacao';
import {Busca,PainelLateral,Selo,Vazio,Paginacao,paginaSegura} from '../componentes/Interface';
import {usarDados,comandar,data,dataPublicacao,normalizar,type Oportunidade,type Estado} from './dados';
import {Pesquisa} from '../busca/Pesquisa';

const dimensoes:Record<string,string>={tecnica:'Aderência técnica',senioridade:'Senioridade',localizacao:'Localização',confiabilidade:'Confiabilidade',acesso_humano:'Acesso humano',condicoes:'Condições'};
export function Oportunidades({navegacao:n}:{navegacao:Filtros}){
 const {dados,erro,atualizar}=usarDados<{itens:Oportunidade[]}>('oportunidades');
 const {dados:estado}=usarDados<Estado>('estado');
 const [aviso,setAviso]=useState(''),[ocupado,setOcupado]=useState(false),[url,setUrl]=useState('');
 const todos=dados?.itens||[],busca=normalizar(n.filtros.get('busca')||'');
 const itens=todos.filter(o=>o.selecao_nacional?.elegivel===true&&(n.filtros.get('arquivadas')==='sim'||o.curadoria!=='arquivada')&&
  (!busca||normalizar(o.titulo+' '+o.empresa+' '+(o.cidade||'')+' '+o.descricao).includes(busca))&&
  (!n.filtros.get('familia')||o.detalhes.familia===n.filtros.get('familia'))&&
  (!n.filtros.get('humano')||o.detalhes.acesso_humano===n.filtros.get('humano'))&&
  (!n.filtros.get('regional')||o.detalhes.regional)&&(!n.filtros.get('priorizadas')||o.curadoria==='priorizada')&&
  (!n.filtros.get('recentes')||o.publicacao?.em_7_dias===true)&&
  (o.detalhes.minimo>=Math.max(65,Number(n.filtros.get('score')||65))));
 const pagina=paginaSegura(n.filtros.get('pagina'),itens.length),selecionada=itens.find(o=>o.id===n.filtros.get('selecionado'));
 async function acao(nome:string,valores:Record<string,unknown>){setOcupado(true);try{const r=await comandar(nome,valores);setAviso(r.id?'Solicitação registrada. Acompanhe a fila abaixo; os resultados aparecerão automaticamente.':'Curadoria atualizada.');await atualizar();}catch(e){setAviso((e as Error).message);}finally{setOcupado(false);}}
 return <div className="e2-area">
  <div className="e2-abertura"><p>Pesquisa por cargo e localidade, evidências explícitas e decisão humana. O score conservador aparece primeiro; o intervalo mostra o que ainda falta confirmar.</p></div>
  {erro&&<p className="aviso erro" role="alert">{erro}</p>}{aviso&&<p className="aviso" role="status">{aviso}</p>}
  {estado&&!estado.perfil.pronto&&<p className="aviso alerta">{estado.perfil.motivo}</p>}
  <details className="e2-fonte-manual"><summary>Consultar endereço de uma fonte permitida</summary><form onSubmit={e=>{e.preventDefault();void acao('descobrir',{url});}}><label>URL pública da vaga<input type="url" required value={url} onChange={e=>setUrl(e.target.value)} placeholder="https://empresa.gupy.io/jobs/…"/></label><button className="botao secundario" disabled={ocupado}>Consultar por leitura</button></form><p>Somente canais permitidos, respeitando robots e limites. A Luna não envia candidaturas.</p></details>
  <div className="e2-filtros"><Busca valor={n.filtros.get('busca')||''} alterar={v=>n.alterar('busca',v)} placeholder="Cargo, empresa, cidade ou requisito…"/>
   <label>Família<select value={n.filtros.get('familia')||''} onChange={e=>n.alterar('familia',e.target.value)}><option value="">Todas</option>{['Suporte/Sustentação','Sistemas/ERP','Infraestrutura/TI','Desenvolvimento/Integrações'].map(f=><option key={f}>{f}</option>)}</select></label>
   <label>Acesso humano<select value={n.filtros.get('humano')||''} onChange={e=>n.alterar('humano',e.target.value)}><option value="">Todos</option>{['A','B','C','D'].map(v=><option key={v}>{v}</option>)}</select></label>
   <label>Score mínimo<select value={n.filtros.get('score')==='80'?'80':'65'} onChange={e=>n.alterar('score',e.target.value)}><option value="65">65 · B</option><option value="80">80 · A</option></select></label>
  </div><p>Vagas nacionais · últimos sete dias · aderência mínima 65/100 · sem impedimentos.</p><div className="e2-opcoes">{[['regional','Sul de Minas'],['priorizadas','Priorizadas'],['arquivadas','Incluir arquivadas']].map(([chave,rotulo])=><label key={chave}><input type="checkbox" checked={n.filtros.get(chave)==='sim'} onChange={e=>n.alterar(chave,e.target.checked?'sim':'')}/>{rotulo}</label>)}</div>
  <div className="e2-lista" aria-live="polite"><header><h2>{itens.length} oportunidades</h2><span>Prioridade pessoal · aderência · região · canal humano · score</span></header>
  {!dados?<p role="status">Consultando oportunidades…</p>:!itens.length?<Vazio titulo="Nenhuma oportunidade neste recorte" descricao="Ajuste os filtros ou consulte as fontes. Anúncios inacessíveis não serão inventados."/>:itens.slice((pagina-1)*12,pagina*12).map(o=><button key={o.id} className="e2-vaga" onClick={()=>n.alterar('selecionado',o.id)}>
   <span className="e2-score"><strong>{o.detalhes.minimo}</strong><small>até {o.detalhes.maximo} / 100</small></span><span className="e2-vaga-texto"><strong>{o.titulo}</strong><span>{o.empresa} · {o.cidade||'Localização a confirmar'}</span><small>{o.detalhes.familia} · publicação: {dataPublicacao(o)} · consultado {data(o.verificada_em)}</small><span className="e2-selos"><Selo tom={o.detalhes.impedimentos.length?'alerta':'sucesso'}>{o.detalhes.impedimentos.length?'Obrigatórios a revisar':'Aderência com evidências'}</Selo><Selo>Acesso {o.detalhes.acesso_humano}</Selo>{o.curadoria==='priorizada'&&<Selo tom="sucesso">Priorizada</Selo>}{o.estado!=='acessivel'&&<Selo tom="alerta">Encerrada</Selo>}</span></span>
  </button>)}<Paginacao total={itens.length} pagina={pagina} alterar={p=>n.alterar('pagina',String(p))}/></div>
  <Pesquisa atualizar={atualizar}/>
  {selecionada&&<PainelLateral largo titulo={selecionada.titulo} subtitulo={selecionada.empresa+' · '+(selecionada.cidade||'Local a confirmar')} fechar={()=>n.alterar('selecionado','')}>
   <div className="e2-acoes"><a className="botao secundario" href={selecionada.url_canonica} target="_blank" rel="noreferrer">Ver anúncio na origem<ExternalLink size={15}/></a><button className="botao secundario" disabled={ocupado} onClick={()=>void acao('curadoria',{id:selecionada.id,situacao:selecionada.curadoria==='priorizada'?'nova':'priorizada'})}><Star size={15}/>{selecionada.curadoria==='priorizada'?'Retirar prioridade':'Priorizar'}</button><button className="botao-texto" onClick={()=>void acao('curadoria',{id:selecionada.id,situacao:selecionada.curadoria==='arquivada'?'nova':'arquivada'})}>{selecionada.curadoria==='arquivada'?'Desarquivar':'Arquivar'}</button></div>
   <h3>DEC-019 · {selecionada.detalhes.minimo}–{selecionada.detalhes.maximo} / 100</h3><p>{selecionada.detalhes.classe_aderencia}. Score {selecionada.detalhes.classe_score}, acesso humano {selecionada.detalhes.acesso_humano}. Nenhum contato realizado.</p>
   {aviso&&<p className="aviso" role="status">{aviso} <a href="#/preparacao">Acompanhar materiais</a></p>}
   {selecionada.detalhes.dimensoes.map(d=><section className="e2-dimensao" key={d.nome}><h4>{dimensoes[d.nome]}<span>{d.minimo===d.maximo?d.minimo:d.minimo+'–'+d.maximo} / {d.peso}</span></h4><p>{d.justificativa}</p></section>)}
   <h3>Requisitos e evidências</h3>{selecionada.detalhes.requisitos.map(r=><details key={r.requisito} className="e2-prova"><summary>{r.requisito} · {r.atendido?'Com evidência':'Sem comprovação'}{r.obrigatorio?' · obrigatório':''}</summary>{r.evidencias.map((e,i)=><p key={i}>{e.texto}<small>{e.natureza} · {e.caminho} · versão {e.versao}</small></p>)}</details>)}
   {!!selecionada.detalhes.impedimentos.length&&<div className="aviso alerta"><h3>Lacunas que prevalecem sobre o score</h3><ul>{selecionada.detalhes.impedimentos.map(p=><li key={p}>{p}</li>)}</ul></div>}<h3>A confirmar</h3><ul>{selecionada.detalhes.incertezas.map(p=><li key={p}>{p}</li>)}</ul>
   <h3>Próximo passo</h3><p>O currículo usado em uma candidatura é salvo pelo método vigente no Cérebro. A preparação de entrevista começa a partir da candidatura acompanhada, depois que o AgenteLocal concluir o envio.</p><div className="e2-acoes">{selecionada.candidaturas_relacionadas>0?<a className="botao secundario" href="#/candidaturas">Abrir candidaturas relacionadas</a>:<span className="texto-secundario">Nenhuma candidatura vinculada a esta oportunidade.</span>}<a className="botao-texto" href="#/preparacao">Consultar preparação existente</a></div>
   <details className="e2-prova"><summary>Descrição integral e datas</summary><p>Publicação: {dataPublicacao(selecionada)} · prazo informado: {data(selecionada.valida_ate)} · consulta: {data(selecionada.verificada_em)}</p><p className="e2-preservar">{selecionada.descricao}</p></details>
  </PainelLateral>}
 </div>;
}
