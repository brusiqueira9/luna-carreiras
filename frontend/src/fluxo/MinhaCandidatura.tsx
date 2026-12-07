import {useEffect,useRef,useState} from 'react';
import {ArrowRight,Check,ExternalLink,FileText,Send,X} from 'lucide-react';
import {usarDados,comandar,api} from '../inteligencia/dados';
import {materialRecente,type Carreira} from './dados';
import './candidatura.css';
import {TesteEnvioZoho,type TesteZoho} from './TesteEnvioZoho';
import {documentoAssinatura} from './assinaturaEmail';

interface Proposta {
 id:string;modo:string;canal:string;versao:number;situacao:string;desafio:string;resumo_sha256:string;expira_em:string;
 bloqueios:string[];aprovada_em?:string;criada_em:string;
 conteudo:{empresa:string;vaga:string;origem:string;destinatario:string;remetente:string;assunto:string;corpo:string;assinatura_html:string;arquivo:string;versao_curriculo:number;pdf_sha256:string;preparacao_id:string;aviso:string;justificativa_estrategica?:{motivo:string;origem_id:string}};
 recibo?:{identificador?:string;natureza?:string;registrado_em?:string;motivo?:string};
}
interface Comunicacao {itens:Proposta[];eventos:{id:number;proposta_id:string;evento:string;criado_em:string}[];respostas:{id:string;assunto:string;natureza:string}[];capacidade:{envio_permitido:boolean;motivo?:string};teste_zoho?:TesteZoho|null;}
const estados:Record<string,string>={revisao:'Confira antes de confirmar',aprovada:'Autorização registrada; aguardando execução',executando:'Execução em andamento',simulada:'Ensaio concluído, sem envio externo',aceita_provedor:'Mensagem aceita pelo Zoho',cancelada:'Revisão cancelada',resultado_incerto:'Resultado incerto: não repetir o envio',interacao_humana:'Sua interação é necessária',falha_antes_envio:'Interrompido antes de enviar a mensagem',falha_rejeitada:'Operação recusada pelo provedor',autorizacao_expirada:'Autorização expirada'};
const horas=(s:string)=>new Date(s).toLocaleString('pt-BR');

export function MinhaCandidatura({id,carreira,entrevista}:{id:string;carreira:Carreira;entrevista:()=>void}){
 const p=materialRecente(carreira.materiais,id,'curriculo');
 const consulta=usarDados<Comunicacao>('comunicacao?'+new URLSearchParams({oportunidade_id:id,...(carreira.ensaioId?{ensaio:carreira.ensaioId}:{})}));
 const atual=consulta.dados?.itens[0];
 const [ocupado,setOcupado]=useState(false),[erro,setErro]=useState(''),[mensagem,setMensagem]=useState(''),[confirmando,setConfirmando]=useState(false),[concordo,setConcordo]=useState(false),[cenario,setCenario]=useState('sucesso');
 const [justificativa,setJustificativa]=useState(''),[origem,setOrigem]=useState('');
 const dialogo=useRef<HTMLDialogElement>(null),retorno=useRef<HTMLButtonElement>(null);
 useEffect(()=>{setConcordo(false);setConfirmando(false);},[atual?.id]);
 useEffect(()=>{if(atual&&!['revisao','aprovada','executando'].includes(atual.situacao))setMensagem('');},[atual?.situacao]);
 useEffect(()=>{if(confirmando){dialogo.current?.showModal();}else if(dialogo.current?.open){dialogo.current.close();retorno.current?.focus();}},[confirmando]);
 async function agir(acao:string,dados:Record<string,unknown>,sucesso:string){setOcupado(true);setErro('');setMensagem('');try{await comandar('comunicacao/'+acao,dados);setMensagem(sucesso);await consulta.atualizar();return true;}catch(e){setErro((e as Error).message);return false;}finally{setOcupado(false);}}
 async function preparar(){if(p)await agir('preparar',{oportunidade_id:id,preparacao_id:p.id,...(carreira.ensaioId?{ensaio:carreira.ensaioId,cenario}:justificativa?{justificativa_estrategica:{motivo:justificativa,origem_id:origem}}:{})},'Revisão preparada. Confira o destino, o conteúdo e o PDF.');}
 if(!p)return <section className="fluxo-etapa-vazia"><h3>Seu currículo vem primeiro</h3><p>Volte a Meu currículo, prepare o PDF desta vaga e conclua a revisão antes de candidatar.</p></section>;
 const andamento=!!atual&&['aprovada','executando'].includes(atual.situacao),incerto=atual?.situacao==='resultado_incerto';
 const podeConfirmar=atual?.situacao==='revisao'&&!atual.bloqueios.length&&new Date(atual.expira_em)>new Date();
 const e=atual?.conteudo;
 const score=carreira.itens.find(o=>o.id===id)?.detalhes.minimo||0;
 const fontes=[...new Map(p.fontes.map(f=>[f.origem_id,f])).values()];
 return <section className="minha-candidatura">
  <header className="material-cabecalho"><div><h3>Minha candidatura</h3><p>Você confere a mensagem inteira e decide se ela pode sair.</p></div>{atual&&<span className="selo">{atual.modo==='ensaio'?'Simulação interna':'Revisão '+atual.versao}</span>}</header>
  {(erro||consulta.erro)&&<p className="aviso erro" role="alert">{erro||consulta.erro}</p>}{mensagem&&<p className="aviso" role="status">{mensagem}</p>}
  <TesteEnvioZoho teste={consulta.dados?.teste_zoho}/>
  {!carreira.ensaioId&&score>=50&&score<65&&<details className="fluxo-detalhe"><summary>Justificativa estratégica para esta faixa de aderência</summary><p>A DEC-019 exige uma razão clara e uma referência comprovada para scores entre 50 e 64. Isso não supera requisitos obrigatórios sem comprovação e não acrescenta fatos ao currículo.</p><label className="campo-formulario">Por que faz sentido continuar?<textarea value={justificativa} minLength={40} maxLength={1500} onChange={ev=>setJustificativa(ev.target.value)}/></label><label className="campo-formulario">Referência no histórico<select value={origem} onChange={ev=>setOrigem(ev.target.value)}><option value="">Escolha uma evidência existente</option>{fontes.map(f=><option key={f.origem_id} value={f.origem_id}>{f.caminho} · versão {f.versao}</option>)}</select></label><p>Prepare a revisão novamente após alterar a justificativa. A aprovação será somente da versão mostrada.</p></details>}
  {carreira.ensaioId&&<details className="fluxo-detalhe"><summary>Cenários de homologação interna</summary><label className="campo-formulario">Cenário<select aria-label="Cenário de homologação" value={cenario} onChange={ev=>setCenario(ev.target.value)}><option value="sucesso">Confirmação sem envio</option><option value="timeout">Resultado incerto</option><option value="interrupcao">Interrupção</option><option value="captcha">CAPTCHA</option><option value="mfa">MFA</option><option value="destinatario_invalido">Destinatário não verificado</option><option value="dado_nao_comprovado">Dado não comprovado</option></select></label><button className="botao secundario" disabled={ocupado} onClick={()=>void preparar()}>Preparar este cenário de teste</button><p>O canal de teste é fictício, restrito a example.invalid. Nenhuma mensagem sai da Luna.</p></details>}
  {!atual?<div className="fluxo-etapa-vazia"><h3>Vamos conferir seu próximo passo</h3><p>A Luna verificará o anúncio, as condições, o canal disponível e o currículo escolhido. Isso prepara uma revisão; não envia nada.</p><button className="botao primario" disabled={ocupado||carreira.bloqueado} onClick={()=>void preparar()}><FileText size={17}/>Preparar candidatura</button></div>:<>
   <p className={'aviso '+(incerto?'alerta':'')} role="status">{estados[atual.situacao]||atual.situacao}{incerto&&'. Não há nova tentativa automática. Confira a pasta Enviados e o comprovante no Zoho antes de qualquer decisão.'}</p>
   {!!atual.bloqueios.length&&<section className="candidatura-bloqueios"><h4>O que falta para seguir</h4><ul>{atual.bloqueios.map(b=><li key={b}>{b}</li>)}</ul></section>}
   {e&&<section className="revisao-candidatura" aria-label="Revisão final da candidatura">
    <h4>Exatamente o que será utilizado</h4>
    <dl className="candidatura-destino"><div><dt>Empresa e vaga</dt><dd>{e.empresa} · {e.vaga}</dd></div><div><dt>Canal</dt><dd>{atual.canal==='email'?'E-mail via Zoho':'Portal oficial · interação manual'}</dd></div><div><dt>De</dt><dd>{e.remetente||'Conta de envio ainda não validada'}</dd></div><div><dt>Para</dt><dd>{e.destinatario||'Nenhum destinatário de e-mail verificado'}</dd></div><div><dt>Anexo</dt><dd><a href={api('preparacoes/'+e.preparacao_id+'/curriculo.pdf')}>{e.arquivo} · versão {e.versao_curriculo}</a></dd></div></dl>
    <h4>{e.assunto}</h4><p className="mensagem-candidatura">{e.corpo}</p>
    {e.justificativa_estrategica&&<p>Justificativa interna informada por você, preservada nesta versão: {e.justificativa_estrategica.motivo}</p>}
    {e.assinatura_html&&<iframe className="assinatura-candidatura" title="Assinatura exata da mensagem" sandbox="" referrerPolicy="no-referrer" srcDoc={documentoAssinatura(e.assinatura_html)}/>}
    <p className="fluxo-rodape">{e.aviso}</p>
   </section>}
   {podeConfirmar&&<div className="fluxo-acoes"><button className="botao primario" ref={retorno} disabled={ocupado} onClick={()=>{setConcordo(false);setConfirmando(true);}}><Send size={17}/>{atual.modo==='ensaio'?'Simular confirmação':'Revisar e autorizar este envio'}</button><button className="botao secundario" disabled={ocupado} onClick={()=>void agir('cancelar',{id:atual.id},'Revisão cancelada. Nenhuma nova mensagem será enviada.')}><X size={16}/>Cancelar revisão</button></div>}
   {atual.situacao==='aprovada'&&<button className="botao secundario" disabled={ocupado} onClick={()=>void agir('cancelar',{id:atual.id},'Solicitação de cancelamento registrada. Confira o estado atualizado.')}>Cancelar antes da execução</button>}
   {!andamento&&!incerto&&!podeConfirmar&&atual.situacao!=='aceita_provedor'&&<div className="fluxo-acoes">{atual.canal==='portal_manual'&&<a className="botao primario" href={e?.origem} target="_blank" rel="noreferrer">Continuar pessoalmente no anúncio<ExternalLink size={16}/></a>}<button className={'botao '+(atual.canal==='portal_manual'?'secundario':'primario')} disabled={ocupado} onClick={()=>void preparar()}>Conferir condições novamente</button></div>}
   {atual.recibo&&<section className="aviso"><h4>{atual.recibo.natureza==='simulacao'?'Resultado do ensaio':'Comprovante do provedor'}</h4><p>{atual.recibo.natureza==='simulacao'?'Simulação; nenhuma entrega a recrutador foi realizada.':'O aceite do Zoho comprova a submissão ao provedor. Entrega, leitura ou interesse do recrutador ainda não estão comprovados.'}</p>{atual.recibo.identificador&&<p>Identificador: <code>{atual.recibo.identificador}</code></p>}{atual.recibo.registrado_em&&<p>{horas(atual.recibo.registrado_em)}</p>}</section>}
   {!!consulta.dados?.respostas.length&&<section><h4>Respostas para conferir</h4>{consulta.dados.respostas.map(r=><p key={r.id}>{r.assunto} · {r.natureza==='referencia_confirmada'?'Referência à mensagem confirmada':'Possível associação; confira a mensagem antes de atualizar o processo.'}</p>)}</section>}
   <details className="fluxo-detalhe"><summary>Histórico desta vaga e detalhes de conferência</summary><p>Aprovações e cancelamentos são preservados. Decisões internas podem ser revistas; mensagens já aceitas pelo provedor não são desfeitas.</p><p>Resumo da versão: <code>{atual.resumo_sha256}</code></p><p>PDF: <code>{e?.pdf_sha256}</code></p><ol>{consulta.dados?.eventos.map(ev=><li key={ev.id}>{horas(ev.criado_em)} · {ev.evento.replaceAll('_',' ')}</li>)}</ol></details>
   {['simulada','aceita_provedor','interacao_humana'].includes(atual.situacao)&&<div className="fluxo-proximo"><button className="botao secundario" onClick={entrevista}>Ir para minha entrevista<ArrowRight size={16}/></button></div>}
  </>}
  <dialog ref={dialogo} className="dialogo-candidatura" onCancel={()=>setConfirmando(false)} onClose={()=>setConfirmando(false)} aria-labelledby="titulo-confirmacao-candidatura">
   <h3 id="titulo-confirmacao-candidatura">{atual?.modo==='ensaio'?'Confirmar ensaio sem envio':'Autorizar somente esta mensagem'}</h3>
   <p>{e?.destinatario} · {e?.assunto}</p><p>{e?.arquivo} · versão {e?.versao_curriculo}</p>
   <p>{atual?.modo==='ensaio'?'Este teste não se comunica com o Zoho nem com recrutadores.':'Sua confirmação permite o upload deste PDF e o envio desta mensagem via Zoho. Não autoriza outras mensagens ou candidaturas.'}</p>
   <label className="confirmacao-contextual"><input type="checkbox" checked={concordo} onChange={ev=>setConcordo(ev.target.checked)}/>Conferi o destinatário, o conteúdo, a assinatura e o PDF desta versão.</label>
   <div className="fluxo-acoes"><button className="botao primario" disabled={!concordo||ocupado||!podeConfirmar} onClick={async()=>{if(atual&&await agir('confirmar',{id:atual.id,confirmo:true,desafio:atual.desafio,resumo_sha256:atual.resumo_sha256},atual.modo==='ensaio'?'Ensaio autorizado, sem envio externo.':'Somente esta versão foi autorizada. Acompanhe o resultado aqui.'))setConfirmando(false);}}><Check size={16}/>{atual?.modo==='ensaio'?'Confirmar somente o ensaio':'Autorizar esta mensagem'}</button><button className="botao secundario" disabled={ocupado} onClick={()=>setConfirmando(false)}>Voltar sem autorizar</button></div>
  </dialog>
 </section>;
}
