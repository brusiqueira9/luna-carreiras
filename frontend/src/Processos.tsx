import type {PainelInicial} from './tipos';
import type {Filtros} from './navegacao';
import {Busca,Paginacao,paginaSegura,Selo,Vazio} from './componentes/Interface';
import {DetalheCandidatura} from './componentes/DetalheCandidatura';
import {nomesProcessos,normalizar,iniciais} from './dados';
import {ArrowUpRight,GitBranch,ArrowRight} from 'lucide-react';

export function Processos({dados,navegacao,atualizar}:{dados:PainelInicial;navegacao:Filtros;atualizar:()=>Promise<void>}){
  const {filtros,alterar}=navegacao;
  const candidaturas=new Map(dados.candidaturas.map(c=>[c.id,c]));
  const itens=dados.processos.filter(p=>{const c=candidaturas.get(p.candidatura_id);return c&&(!filtros.get('estado')||p.situacao===filtros.get('estado'))&&normalizar(`${c.empresa} ${c.vaga} ${p.etapa||''}`).includes(normalizar(filtros.get('busca')||''));});
  const pagina=paginaSegura(filtros.get('pagina'),itens.length,9);
  const selecionado=dados.processos.find(p=>p.id===filtros.get('selecionado'));
  const candidatura=selecionado&&candidaturas.get(selecionado.candidatura_id);
  return <>
    <div className="resumo-processos">{Object.entries(nomesProcessos).map(([s,n])=><button className={filtros.get('estado')===s?'ativo':''} key={s} onClick={()=>alterar('estado',filtros.get('estado')===s?'':s)}><span className={'ponto-etapa etapa-'+s}/><span>{n}</span><strong>{dados.processos.filter(p=>p.situacao===s).length}</strong></button>)}</div>
    <div className="barra-filtros isolada"><Busca valor={filtros.get('busca')||''} alterar={v=>alterar('busca',v)} rotulo="Buscar processo" placeholder="Buscar empresa, vaga ou anotação…"/><span className="texto-secundario">{itens.length} processos</span></div>
    {!itens.length?<Vazio titulo="Nenhum processo encontrado" descricao="Ajuste a busca ou selecione outro estado do histórico."/>:<div className="grade-processos">{itens.slice((pagina-1)*9,pagina*9).map(p=>{const c=candidaturas.get(p.candidatura_id)!;return <article className="superficie cartao-processo" key={p.id}><header><span className="avatar-empresa">{iniciais(c.empresa)}</span><Selo tom={p.situacao==='etapa'?'sucesso':p.situacao==='negativa'?'discreto':'neutro'}>{nomesProcessos[p.situacao]||p.situacao}</Selo></header><h2>{c.vaga}</h2><p className="empresa-processo">{c.empresa}</p><div className="anotacao-processo"><GitBranch size={16}/><span>{p.etapa||'Sem anotação de etapa disponível.'}</span></div><footer><button className="botao-texto" onClick={()=>alterar('selecionado',p.id)}>Ver processo<ArrowRight size={15}/></button><a className="botao-icone" aria-label={`Buscar mensagens de ${c.empresa}`} href={`#/mensagens?busca=${encodeURIComponent(c.empresa)}`}><ArrowUpRight size={17}/></a></footer></article>;})}</div>}
    <Paginacao total={itens.length} pagina={pagina} tamanho={9} alterar={p=>alterar('pagina',String(p))}/>
    {candidatura&&<DetalheCandidatura atualizar={atualizar} item={candidatura} processo={selecionado} fechar={()=>alterar('selecionado','')}/>}
    <p className="nota-pagina">Entrevistas e prazos só aparecem na agenda quando estão registrados. Mensagens por empresa são uma busca, não uma associação confirmada.</p>
  </>;
}
