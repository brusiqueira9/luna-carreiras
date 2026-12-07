import {useState} from 'react';
import {AssociarMensagem} from './componentes/AssociarMensagem';
import {Mail,MailOpen,Link2,ShieldCheck,ArrowRight} from 'lucide-react';
import type {PainelInicial} from './tipos';
import type {Filtros} from './navegacao';
import {Busca,CampoDados,Paginacao,paginaSegura,Selo,Vazio,Voltar} from './componentes/Interface';
import {dataHumana,encontrarPendencia,iniciais,normalizar} from './dados';
import './acompanhamento/estilos.css';

export function Mensagens({dados,navegacao,atualizar}:{dados:PainelInicial;navegacao:Filtros;atualizar:()=>Promise<void>}){
  const [associando,setAssociando]=useState(false);
  const {filtros,alterar}=navegacao;const classe=filtros.get('classe')||'todas';
  const itens=dados.comunicacoes.filter(m=>(classe==='todas'||m.situacao===classe)&&normalizar(`${m.assunto} ${m.remetente||''}`).includes(normalizar(filtros.get('busca')||'')));
  const pagina=paginaSegura(filtros.get('pagina'),itens.length,10);
  const selecionada=itens.find(m=>m.id===filtros.get('selecionado'));
  let tentativaPendente=false;try{tentativaPendente=!!selecionada&&!!sessionStorage.getItem('luna-carreiras.mensagem.associacao.v1.'+selecionada.id);}catch{}
  const pendencia=selecionada&&encontrarPendencia(selecionada,dados.pendencias);
  return <section className={`superficie caixa-entrada ${selecionada?'com-mensagem':''}`}>
    <div className="barra-filtros"><Busca valor={filtros.get('busca')||''} alterar={v=>alterar('busca',v)} rotulo="Buscar mensagem" placeholder="Buscar por assunto ou remetente…"/><span className="selo-leitura"><ShieldCheck size={15}/>Caixa postal preservada</span></div>
    <div className="abas abas-caixa" aria-label="Classificação das mensagens">{[['relevante','Profissionais'],['ambigua','A revisar'],['descartada','Descartadas'],['todas','Todas']].map(([id,t])=><button key={id} className={classe===id?'selecionado':''} aria-pressed={classe===id} onClick={()=>{alterar('classe',id);alterar('selecionado','');}}>{t}<span>{dados.comunicacoes.filter(m=>id==='todas'||m.situacao===id).length}</span></button>)}</div>
    <div className="divisao-caixa"><div className="lista-mensagens">
      {!itens.length?<Vazio titulo="Nenhuma mensagem encontrada" descricao="Tente outro assunto, remetente ou classificação."/>:<ul>{itens.slice((pagina-1)*10,pagina*10).map(m=><li key={m.id}><button className={selecionada?.id===m.id?'mensagem-selecionada':''} onClick={()=>alterar('selecionado',m.id)}><span className="avatar-remetente">{iniciais(m.remetente||m.assunto)}</span><div><header><strong>{m.remetente||'Remetente não informado'}</strong><time>{dataHumana(m.criado_em)}</time></header><p>{m.assunto}</p><Selo tom={m.situacao==='ambigua'?'alerta':'neutro'}>{m.situacao==='ambigua'?'A revisar':m.situacao==='descartada'?'Descartada':'Profissional'}</Selo></div></button></li>)}</ul>}
      <Paginacao total={itens.length} pagina={pagina} tamanho={10} alterar={p=>alterar('pagina',String(p))}/>
    </div>
    <section className="detalhe-mensagem" aria-label="Detalhes da mensagem">
      {selecionada?<><div className="voltar-mensagem"><Voltar onClick={()=>alterar('selecionado','')}/></div><div className="cabecalho-mensagem"><span className="icone-cabecalho"><MailOpen size={22}/></span><Selo tom={selecionada.situacao==='ambigua'?'alerta':'sucesso'}>{selecionada.situacao==='ambigua'?'Classificação pendente':selecionada.situacao==='descartada'?'Mensagem descartada':'Mensagem profissional'}</Selo></div><h2>{selecionada.assunto}</h2><dl className="grade-dados"><CampoDados rotulo="Remetente">{selecionada.remetente}</CampoDados><CampoDados rotulo="Recebida em">{dataHumana(selecionada.criado_em,true)}</CampoDados><CampoDados rotulo="Origem">Zoho Mail</CampoDados></dl>
      {selecionada.conteudo?<p className="texto-longo evidencia-preservada">{selecionada.conteudo}</p>:<div className="conteudo-indisponivel"><Mail size={24}/><h3>Conteúdo integral não disponível aqui</h3><p>Esta visualização preserva assunto, remetente e classificação. A mensagem original permanece na sua caixa postal.</p></div>}
      <section className="bloco-detalhe"><h3><Link2 size={16}/>Associação com candidatura</h3>{selecionada.candidaturas_ids?.map(id=><a className="botao secundario" key={id} href={'#/candidaturas?selecionado='+encodeURIComponent(id)}>Abrir candidatura associada<ArrowRight size={16}/></a>)}{selecionada.motivo_acompanhamento&&<p>{selecionada.motivo_acompanhamento}</p>}{(!selecionada.candidaturas_ids?.length||tentativaPendente)&&<button className="botao primario" onClick={()=>setAssociando(true)}><Link2 size={15}/>{tentativaPendente?'Conferir associação pendente':'Associar a uma candidatura'}</button>}<p>{selecionada.candidaturas_ids?.length?'O vínculo foi confirmado. Correções ficam no histórico da candidatura.':pendencia?'Há uma pendência de associação correspondente a esta mensagem. Confira o contexto antes de decidir.':'Nenhum vínculo verificável está disponível nesta consulta.'}</p>{pendencia&&<a className="botao secundario" href={`#/pendencias?selecionado=${pendencia.id}`}>Revisar associação<ArrowRight size={16}/></a>}</section>
      <p className="nota-leitura"><ShieldCheck size={15}/>Nenhuma ação desta tela altera ou envia mensagens no Zoho.</p></>:<Vazio titulo="Uma conversa por vez" descricao="Selecione uma mensagem para conferir o remetente, a classificação e as opções de revisão disponíveis."/>}
    </section></div>
    {associando&&selecionada&&<AssociarMensagem key={selecionada.id} mensagem={selecionada} candidaturas={dados.candidaturas} atualizar={atualizar} fechar={()=>setAssociando(false)}/>}
  </section>;
}
