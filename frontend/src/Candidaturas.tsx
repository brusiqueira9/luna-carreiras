import {lazy,Suspense,useMemo,useState} from 'react';
import {ArrowUpDown,ChevronRight,Columns3,ListFilter,Plus,Table2} from 'lucide-react';
import type {Candidatura,PainelInicial} from './tipos';
import type {Filtros} from './navegacao';
import {Busca,Paginacao,Vazio,paginaSegura} from './componentes/Interface';
import {DetalheCandidatura} from './componentes/DetalheCandidatura';
import {dataHumana,lerEvidencia,nomesProcessos,normalizar,origemCandidatura,situacaoEnvio} from './dados';
import {usarAcoesCandidaturas} from './usarAcoesCandidaturas';
const NovaCandidatura=lazy(()=>import('./acompanhamento/NovaCandidatura'));
const tamanhoPagina=20;
export function Candidaturas({dados,navegacao,atualizar,atualizado=''}:{dados:PainelInicial;navegacao:Filtros;atualizar:()=>Promise<void>;atualizado?:string}){
 const [cadastro,setCadastro]=useState(false);
 const {filtros,alterar}=navegacao;
 const busca=filtros.get('busca')||'',estado=filtros.get('estado')||'',envio=filtros.get('envio')||'',origem=filtros.get('origem')||'';
 const itens=useMemo(()=>dados.candidaturas.filter(c=>normalizar(`${c.empresa} ${c.vaga} ${lerEvidencia(c).codigo||''}`).includes(normalizar(busca))&&(!estado||(c.processo||'sem-processo')===estado)&&(!envio||(envio==='confirmada'&&c.situacao==='confirmada')||(envio==='descoberta'&&c.situacao==='descoberta'))&&(!origem||origemCandidatura(c)===origem)).sort((a,b)=>filtros.get('ordem')==='empresa'?a.empresa.localeCompare(b.empresa,'pt-BR'):(lerEvidencia(b).data||'').localeCompare(lerEvidencia(a).data||'')),[dados.candidaturas,busca,estado,envio,origem,filtros.toString()]);
 const pagina=paginaSegura(filtros.get('pagina'),itens.length,tamanhoPagina);
 const visiveis=useMemo(()=>itens.slice((pagina-1)*tamanhoPagina,pagina*tamanhoPagina),[itens,pagina]);
 const acoes=usarAcoesCandidaturas(visiveis,atualizado);
 const selecao=dados.candidaturas.find(c=>c.id===filtros.get('selecionado'));
 const quadro=filtros.get('ver')==='kanban';
 const grupos=[...new Set(visiveis.map(c=>c.processo||'sem-processo'))];
 const recortes=[{nome:'Todas',estado:'',envio:'',total:dados.candidaturas.length},{nome:'Em etapa',estado:'etapa',envio:'',total:dados.candidaturas.filter(c=>c.processo==='etapa').length},{nome:'Aguardando retorno',estado:'aguardando',envio:'',total:dados.candidaturas.filter(c=>c.processo==='aguardando').length},{nome:'Negativas',estado:'negativa',envio:'',total:dados.candidaturas.filter(c=>c.processo==='negativa').length}];
 function enderecoRecorte(estadoNovo:string,envioNovo=''){
  const p=new URLSearchParams(filtros);p.delete('pagina');p.delete('selecionado');
  for(const [k,v] of [['estado',estadoNovo],['envio',envioNovo]])if(v)p.set(k,v);else p.delete(k);
  return '#/candidaturas'+(p.size?'?'+p.toString():'');
 }
 function linha(c:Candidatura){const evidencia=lerEvidencia(c),acao=acoes[c.id];return <tr key={c.id} className={selecao?.id===c.id?'registro-selecionado':''}>
  <td className="coluna-identidade"><span className={'estado-registro estado-'+(c.processo||'sem-processo')} aria-label={nomesProcessos[c.processo||'']||'Sem processo'}/><span>{evidencia.codigo||'Sem código'}</span></td>
  <td className="coluna-vaga"><button onClick={()=>alterar('selecionado',c.id)}><strong>{c.vaga}</strong><small>{c.empresa}</small></button></td>
  <td className="coluna-empresa">{c.empresa}</td>
  <td className="coluna-proximo" data-coluna="Próximo passo"><span className={acao?.indisponivel?'texto-alerta':''}>{acao?.proximoPasso||'Consultando acompanhamento…'}</span>{acao?.data&&<small>{dataHumana(acao.data,true)}</small>}</td>
  <td className="coluna-envio" data-coluna="Envio"><span className={'envio-registro '+(c.situacao==='confirmada'?'envio-confirmado':'envio-incerto')}>{situacaoEnvio(c)}</span></td>
  <td className="coluna-data" data-coluna="Data">{dataHumana(evidencia.data)}</td>
  <td className="coluna-abrir"><button className="botao-icone" aria-label={`Abrir detalhes de ${c.empresa}`} onClick={()=>alterar('selecionado',c.id)}><ChevronRight size={15}/></button></td>
 </tr>;}
 return <div className="registro-candidaturas">
  <div className="vistas-registros"><nav aria-label="Recortes de candidaturas">{recortes.map(r=><a key={r.nome} href={enderecoRecorte(r.estado,r.envio)} aria-current={estado===r.estado&&envio===r.envio?'page':undefined}>{r.nome}<small>{r.total}</small></a>)}</nav><div className="acoes-vistas"><button className="botao-icone" aria-label="Visualização em tabela" aria-pressed={!quadro} onClick={()=>alterar('ver','tabela')}><Table2 size={14}/></button><button className="botao-icone" aria-label="Visualização em quadro" aria-pressed={quadro} onClick={()=>alterar('ver','kanban')}><Columns3 size={14}/></button><button className="botao primario" onClick={()=>setCadastro(true)}><Plus size={14}/><span>Adicionar candidatura</span></button></div></div>
  <div className="filtros-registros"><Busca valor={busca} alterar={v=>alterar('busca',v)} rotulo="Buscar candidatura" placeholder="Empresa, cargo ou identificador…"/><div className="filtros-complementares"><label><ListFilter size={13}/><span className="sr-only">Processo</span><select aria-label="Processo" value={estado} onChange={e=>alterar('estado',e.target.value)}><option value="">Situação</option>{Object.entries(nomesProcessos).map(([v,t])=><option key={v} value={v}>{t}</option>)}<option value="sem-processo">Sem processo</option></select></label><label><span className="sr-only">Envio</span><select aria-label="Envio" value={envio} onChange={e=>alterar('envio',e.target.value)}><option value="">Todos os envios</option><option value="confirmada">Confirmado</option><option value="descoberta">Oportunidade registrada</option></select></label><label><span className="sr-only">Origem</span><select aria-label="Origem" value={origem} onChange={e=>alterar('origem',e.target.value)}><option value="">Origem</option>{[...new Set(dados.candidaturas.map(origemCandidatura))].map(o=><option key={o}>{o}</option>)}</select></label></div><label className="ordem-registros"><ArrowUpDown size={13}/><select aria-label="Ordenar candidaturas" value={filtros.get('ordem')||'data'} onChange={e=>alterar('ordem',e.target.value)}><option value="data">Mais recentes</option><option value="empresa">Empresa A–Z</option></select></label></div>
  {(busca||estado||envio||origem)&&<div className="recorte-aplicado"><span>{itens.length} registros no recorte</span><button className="botao-texto" onClick={()=>{window.location.hash='#/candidaturas';}}>Limpar filtros</button></div>}
  {!itens.length?<Vazio titulo={dados.candidaturas.length?'Nenhuma candidatura neste filtro':'Seu acompanhamento começa aqui'} descricao={dados.candidaturas.length?'Altere a busca ou remova os filtros para retomar os registros.':'Envios confirmados pelo AgenteLocal aparecem após a sincronização. Você também pode registrar candidaturas já realizadas.'}/>:quadro?<div className="quadro-registros">{grupos.map(g=><section key={g}><header><span className={'estado-registro estado-'+g}/><h2>{nomesProcessos[g]||'Sem processo'}</h2><small>{visiveis.filter(c=>(c.processo||'sem-processo')===g).length}</small></header>{visiveis.filter(c=>(c.processo||'sem-processo')===g).map(c=><button key={c.id} className="registro-quadro" onClick={()=>alterar('selecionado',c.id)}><small>{lerEvidencia(c).codigo||'Sem código de origem'}</small><strong>{c.vaga}</strong><span>{c.empresa}</span><p>{acoes[c.id]?.proximoPasso||'Consultando acompanhamento…'}</p><small>{situacaoEnvio(c)}</small></button>)}</section>)}</div>:<div className="lista-registros"><table><caption className="sr-only">Candidaturas, comprovação do envio e próximo passo</caption><thead><tr><th>Identificador</th><th>Vaga</th><th className="coluna-empresa">Empresa</th><th>Próximo passo</th><th>Envio</th><th>Data</th><th><span className="sr-only">Abrir candidatura</span></th></tr></thead>{grupos.map(g=><tbody key={g}><tr className="grupo-registros"><th colSpan={7}><span className={'estado-registro estado-'+g}/><strong>{nomesProcessos[g]||'Sem processo'}</strong><small>{itens.filter(c=>(c.processo||'sem-processo')===g).length}</small></th></tr>{visiveis.filter(c=>(c.processo||'sem-processo')===g).map(linha)}</tbody>)}</table></div>}
  <Paginacao total={itens.length} pagina={pagina} tamanho={tamanhoPagina} alterar={p=>alterar('pagina',String(p))}/><p className="rodape-registros">Comprovação do envio e etapa seletiva são informações distintas. Silêncio não é negativa.</p>
  {cadastro&&<Suspense fallback={<p role="status">Abrindo cadastro…</p>}><NovaCandidatura fechar={()=>setCadastro(false)} atualizar={atualizar}/></Suspense>}
  {selecao&&<DetalheCandidatura key={selecao.id} atualizar={atualizar} item={selecao} processo={dados.processos.find(p=>p.candidatura_id===selecao.id)} fechar={()=>alterar('selecionado','')}/>}
 </div>;
}
