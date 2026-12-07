import {useRef,useState,type FormEvent} from 'react';
import {enviarArquivo,executarComando,obterJson,prefixoAplicacao} from '../cliente';
import {PainelLateral} from '../componentes/Interface';
import {chaveOrigemCandidatura,origensCandidatura} from '../dados';
import './estilos.css';

const armazenamento='luna-carreiras.cadastro.pendente.v1';
const tamanhoMaximoPdf=10*1024*1024;
type Tentativa={empresa:string;vaga:string;data_fato:string;origem:string;evidencia:string;chave:string;id?:string;anexoPendente?:boolean};

function hoje(){return new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());}
function lerTentativa():Tentativa|null{
 try{
  const t=JSON.parse(sessionStorage.getItem(armazenamento)||'null');
  return t&&typeof t.empresa==='string'&&typeof t.vaga==='string'&&typeof t.data_fato==='string'&&typeof t.origem==='string'&&typeof t.evidencia==='string'&&typeof t.chave==='string'&&(!t.id||typeof t.id==='string')&&(!t.anexoPendente||t.anexoPendente===true)?t:null;
 }catch{return null;}
}

export default function NovaCandidatura({fechar,atualizar}:{fechar:()=>void;atualizar:()=>Promise<void>}){
 const [tentativa,setTentativa]=useState<Tentativa|null>(lerTentativa),[erro,setErro]=useState(''),[ocupado,setOcupado]=useState(false),[arquivo,setArquivo]=useState<File|null>(null);
 const formulario=useRef<HTMLFormElement>(null);
 function guardar(t:Tentativa|null){setTentativa(t);try{if(t)sessionStorage.setItem(armazenamento,JSON.stringify(t));else sessionStorage.removeItem(armazenamento);}catch{} }
 async function concluir(t:Tentativa,anexo:File|null=arquivo){
  setOcupado(true);setErro('');guardar(t);
  try{
   if(!t.id){
    const r=await executarComando('acompanhamento/cadastrar',{empresa:t.empresa,vaga:t.vaga,data_fato:t.data_fato,origem:t.origem,evidencia:t.evidencia,chave:t.chave});
    t={...t,id:String(r.id),anexoPendente:Boolean(anexo)};guardar(t);
   }
   if(t.anexoPendente){
    if(!anexo)throw new Error('O cadastro foi aceito. Selecione novamente o currículo PDF para concluir o anexo.');
    await enviarArquivo('acompanhamento/curriculo-manual?candidatura_id='+encodeURIComponent(t.id!),anexo);
    t={...t,anexoPendente:false};guardar(t);setArquivo(null);
   }
   formulario.current?.reset();
   await atualizar();
   const leitura=await obterJson<{itens:{id:string}[]}>(prefixoAplicacao()+'/api/candidaturas');
   if(!leitura.itens.some(item=>item.id===t.id))throw new Error('Cadastro aceito ainda não disponível na consulta.');
   window.location.hash='#/candidaturas?selecionado='+encodeURIComponent(t.id!);
   guardar(null);fechar();
  }catch(e){
   const mensagem=e instanceof Error?e.message:'Confira os dados e tente novamente.';
   if(e&&typeof e==='object'&&'status' in e&&(e.status===400||e.status===403)&&!t.id){guardar(null);setErro(mensagem);}
   else if(t.anexoPendente)setErro(t.id?'Cadastro registrado, mas o PDF ainda não foi anexado. Selecione o arquivo novamente.':mensagem);
   else setErro(t.id?'Cadastro registrado. A leitura está pendente; confira o registro para continuar.':'Não foi possível confirmar o cadastro. Confira a tentativa antes de criar outro registro.');
  }finally{setOcupado(false);}
 }
 function salvar(e:FormEvent<HTMLFormElement>){
  e.preventDefault();if(ocupado)return;
  const v=Object.fromEntries(new FormData(e.currentTarget));
  const anexo=arquivo;
  if(anexo&&(anexo.type!=='application/pdf'&&!anexo.name.toLowerCase().endsWith('.pdf'))){setErro('Anexe um arquivo PDF.');return;}
  if(anexo&&anexo.size>tamanhoMaximoPdf){setErro('O currículo PDF deve ter no máximo 10 MB.');return;}
  void concluir(tentativa||{empresa:String(v.empresa),vaga:String(v.vaga),data_fato:String(v.data_fato),origem:String(v.origem),evidencia:String(v.evidencia||''),chave:crypto.randomUUID(),anexoPendente:Boolean(anexo)},anexo);
 }
 return <PainelLateral titulo="Adicionar candidatura" fechar={()=>{if(!ocupado)fechar();}}><div className="acompanhamento">
  <p>Registre a candidatura para acompanhar o processo. A data e a origem ficam preservadas; a evidência inicial confirma o envio quando informada.</p>
  {erro&&<p role="alert" className="aviso erro">{erro}</p>}
  {tentativa&&<div className="aviso alerta" role="status"><p>{tentativa.id?'O cadastro foi aceito. Retome a consulta do registro.':'Há um cadastro aguardando confirmação. A conferência usa os mesmos dados e a mesma tentativa.'}</p><button type="button" className="botao secundario" disabled={ocupado} onClick={()=>void concluir(tentativa)}>{ocupado?'Conferindo…':'Conferir cadastro'}</button></div>}
  <form ref={formulario} className="acomp-form" onSubmit={salvar}><fieldset disabled={ocupado||!!tentativa}>
   <label>Empresa<input name="empresa" required maxLength={180} defaultValue={tentativa?.empresa}/></label>
   <label>Vaga<input name="vaga" required maxLength={250} defaultValue={tentativa?.vaga}/></label>
   <div className="acomp-dupla"><label>Data do fato<input type="date" name="data_fato" required defaultValue={tentativa?.data_fato||hoje()}/></label><label>Origem da candidatura<select name="origem" required defaultValue={chaveOrigemCandidatura(tentativa?.origem)}><option value="">Selecione a origem</option>{origensCandidatura.map(([nome,valor])=><option key={valor} value={valor}>{nome}</option>)}</select></label></div>
   <p className="texto-secundario">O código será gerado automaticamente a partir da origem, por exemplo LI-01, IN-01 ou GO-01.</p>
   <label>Primeira evidência de confirmação do envio <span className="texto-secundario">(opcional)</span><textarea name="evidencia" maxLength={4000} rows={4} defaultValue={tentativa?.evidencia} placeholder="Ex.: confirmação exibida no portal, protocolo ou mensagem recebida…"/></label>
   <label>Currículo enviado em PDF <span className="texto-secundario">(opcional, máximo 10 MB)</span><input name="curriculo" type="file" accept="application/pdf,.pdf" onChange={e=>setArquivo(e.target.files?.[0]||null)}/></label>
   <button className="botao primario" disabled={ocupado||!!tentativa}>{ocupado?'Salvando…':'Adicionar candidatura'}</button>
  </fieldset></form>
  {tentativa?.anexoPendente&&<div className="aviso alerta"><p>O cadastro foi aceito, mas o PDF ainda não foi anexado. Selecione o arquivo novamente para concluir.</p><label>Currículo PDF<input type="file" accept="application/pdf,.pdf" onChange={e=>setArquivo(e.target.files?.[0]||null)}/></label><button type="button" className="botao secundario" disabled={ocupado||!arquivo} onClick={()=>void concluir(tentativa,arquivo)}>{ocupado?'Anexando…':'Anexar currículo'}</button></div>}
 </div></PainelLateral>;
}
