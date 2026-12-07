import {api} from '../inteligencia/dados';
import {documentoAssinatura} from './assinaturaEmail';

export interface TesteZoho {
 id:string;situacao:string;resumo_sha256:string;concluido_em?:string;
 conteudo:{destinatario:string;remetente:string;assunto:string;corpo:string;arquivo:string;pdf_sha256:string;assinatura_html:string};
 recibo?:{identificador:string;natureza:string;registrado_em:string};
}
const nomes:Record<string,string>={revisao:'Aguardando aprovação específica da mensagem',aprovado:'Aprovação registrada; aguardando execução',executando:'Uma tentativa em andamento',aceito:'Envio aceito pelo Zoho',incerto:'Resultado incerto. Não repetir o envio.',falha_antes_envio:'Teste interrompido antes da mensagem',recusado:'Operação recusada pelo Zoho',expirado:'Autorização expirada'};
export function TesteEnvioZoho({teste}:{teste?:TesteZoho|null}){
 if(!teste)return null;
 const c=teste.conteudo;
 return <details className="fluxo-detalhe teste-envio-zoho"><summary>Teste supervisionado da integração Zoho · {nomes[teste.situacao]||teste.situacao}</summary>
  <p role="status">{nomes[teste.situacao]||teste.situacao}</p>
  <p>Envio técnico somente para sua própria conta. Não registra candidatura nem contato com a empresa desta vaga. Visualizar esta revisão não autoriza o envio.</p>
  <dl className="candidatura-destino"><div><dt>De</dt><dd>{c.remetente}</dd></div><div><dt>Para</dt><dd>{c.destinatario}</dd></div><div><dt>Assunto</dt><dd>{c.assunto}</dd></div><div><dt>Anexo</dt><dd><a href={api('comunicacao?teste_pdf='+encodeURIComponent(teste.id))}>{c.arquivo}</a></dd></div></dl>
  <p className="mensagem-candidatura">{c.corpo}</p>
  <iframe className="assinatura-candidatura" title="Assinatura Zoho do teste supervisionado" sandbox="" referrerPolicy="no-referrer" srcDoc={documentoAssinatura(c.assinatura_html)}/>
  {teste.recibo&&<p>Identificador Zoho: <code>{teste.recibo.identificador}</code> · {new Date(teste.recibo.registrado_em).toLocaleString('pt-BR')}. Aceite do provedor; entrega e leitura pelo destinatário são verificações distintas.</p>}
  <details><summary>Conferir versão e integridade</summary><p>Teste: <code>{teste.id}</code></p><p>Mensagem: <code>{teste.resumo_sha256}</code></p><p>PDF: <code>{c.pdf_sha256}</code></p></details>
 </details>;
}
