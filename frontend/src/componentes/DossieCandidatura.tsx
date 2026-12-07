import {useState} from 'react';
import {BookOpen,Eye,FileText,Hash,RefreshCw,ShieldCheck} from 'lucide-react';
import type {Candidatura} from '../tipos';
import {obterArquivo,obterJson,prefixoAplicacao} from '../cliente';
import {dataHumana,lerEvidencia} from '../dados';
import {CampoDados,Selo,Vazio} from './Interface';
import './dossie.css';

type Documento={id:string;tipo:string;versao:string;origem:string;criado_em:string};
type Preparacao={titulo:string;natureza:string;perguntas:{pergunta:string;resposta:string}[];casos:{id?:string;texto?:string}[]};
type Leitura={documentos:Documento[];referencia_cerebro:Record<string,string>;curriculo_pdf?:{disponivel:boolean;arquivo?:string;versao?:string|null;hash?:string|null}};

export function DossieCandidatura({item}:{item:Candidatura}){
  const [leitura,setLeitura]=useState<Leitura|null>(null);
  const [preparacao,setPreparacao]=useState<Preparacao|null>(null);
  const [carregando,setCarregando]=useState(false);
  const [abrindoPdf,setAbrindoPdf]=useState(false);
  const [erro,setErro]=useState('');
  const evidencia=lerEvidencia(item);
  async function consultar(){
    if(carregando)return;
    setCarregando(true);setErro('');
    try{
      const base=prefixoAplicacao();
      const [acomp,prep]=await Promise.all([
        obterJson<Leitura&{candidatura?:unknown}>(base+'/api/acompanhamento?candidatura_id='+encodeURIComponent(item.id)),
        obterJson<Preparacao>(base+'/api/acompanhamento/preparacao?candidatura_id='+encodeURIComponent(item.id))
      ]);
      setLeitura(acomp);setPreparacao(prep);
    }catch{setErro('Não foi possível consultar o dossiê. Os registros da candidatura permanecem preservados; tente novamente.');}
    finally{setCarregando(false);}
  }
  async function abrirCurriculo(){
    if(abrindoPdf)return;
    const janela=window.open('about:blank','_blank');
    setAbrindoPdf(true);setErro('');
    try{
      const pdf=await obterArquivo('acompanhamento/curriculo.pdf',{candidatura_id:item.id});
      const url=URL.createObjectURL(pdf);
      if(!janela)throw new Error('Permita a abertura de nova aba para visualizar o PDF.');
      janela.location.href=url;
      window.setTimeout(()=>URL.revokeObjectURL(url),60000);
    }catch(erro){
      janela?.close();
      setErro(erro instanceof Error?erro.message:'Não foi possível abrir o currículo enviado.');
    }finally{setAbrindoPdf(false);}
  }
  const referencia=leitura?.referencia_cerebro||{};
  const documentos=leitura?.documentos||[];
  const curriculoPdf=leitura?.curriculo_pdf;
  const hash=referencia.pdf_sha256||evidencia.pdf_sha256||evidencia.hash_pdf||referencia.validacao_sha256||evidencia.validacao_sha256;
  return <section className="dossie-candidatura" aria-label="Dossiê da candidatura">
    <header className="dossie-cabecalho"><div><h3>Dossiê da candidatura</h3><p>Currículo usado no envio e preparação para a próxima conversa.</p></div><button className="botao secundario" onClick={()=>void consultar()} disabled={carregando}><RefreshCw size={14}/>{carregando?'Consultando…':'Consultar preparação'}</button></header>
    {erro&&<div className="aviso erro" role="alert"><p>{erro}</p><button className="botao-texto" onClick={()=>void consultar()}>Tentar novamente</button></div>}
    <div className="dossie-grade">
      <article className="dossie-bloco">
        <header><span className="dossie-icone"><FileText size={18}/></span><div><h4>Currículo do envio</h4><p>{curriculoPdf?.disponivel?'PDF preservado do envio real':'Fonte oficial: Cérebro'}</p></div><Selo tom="sucesso">Rastreável</Selo></header>
        <dl className="grade-dados">
          <CampoDados rotulo="Identificador">{referencia.codigo||evidencia.codigo||'Registro sem código informado'}</CampoDados>
          <CampoDados rotulo="Data do envio">{dataHumana(referencia.data||evidencia.data)}</CampoDados>
          <CampoDados rotulo="Versão">{referencia.versao||evidencia.versao||'Método vigente'}</CampoDados>
          <CampoDados rotulo="Origem">{referencia.origem||evidencia.origem||'Cérebro'}</CampoDados>
          <CampoDados rotulo="Arquivo">{curriculoPdf?.arquivo||'Referência preservada'}</CampoDados>
          <CampoDados rotulo="Integridade"><span className="dossie-hash"><Hash size={13}/>{hash?hash.slice(0,16)+'…':'Hash não informado'}</span></CampoDados>
        </dl>
        {curriculoPdf?.disponivel?<button className="botao secundario dossie-pdf" onClick={()=>void abrirCurriculo()} disabled={abrindoPdf}><Eye size={14}/>{abrindoPdf?'Abrindo PDF…':'Ver PDF do currículo enviado'}</button>:leitura&&<p className="dossie-nota"><ShieldCheck size={15}/>O PDF do currículo enviado não está disponível nesta candidatura; a referência e os metadados continuam preservados.</p>}
        {documentos.length>0&&<details className="dossie-fontes"><summary>{documentos.length} referência(s) de documento vinculada(s)</summary>{documentos.map(d=><p key={d.id}><strong>{d.tipo}</strong> · versão {d.versao} · {d.origem} · {dataHumana(d.criado_em,true)}</p>)}</details>}
      </article>
      <article className="dossie-bloco dossie-entrevista">
        <header><span className="dossie-icone"><BookOpen size={18}/></span><div><h4>Preparação para entrevista</h4><p>Baseada no histórico confirmado e no contexto da candidatura.</p></div></header>
        {!preparacao&&!carregando?<Vazio titulo="Preparação ainda não consultada" descricao="Consulte para carregar perguntas, casos e pontos a confirmar. Nada é enviado externamente."/>:carregando?<p className="dossie-carregando" role="status">Consultando fontes e preparação…</p>:preparacao&&<>
          <p className="dossie-natureza">{preparacao.natureza}</p>
          <div className="dossie-perguntas">{preparacao.perguntas.slice(0,3).map(p=><article key={p.pergunta}><strong>{p.pergunta}</strong><p>{p.resposta}</p></article>)}</div>
          {!!preparacao.casos.length&&<details className="dossie-fontes"><summary>{preparacao.casos.length} experiência(s) confirmada(s) para selecionar</summary>{preparacao.casos.slice(0,6).map((c,i)=><p key={c.id||String(i)}>{c.texto||'Experiência documentada no histórico.'}</p>)}</details>}
          <a className="botao-texto" href={'#/entrevista?candidatura='+encodeURIComponent(item.id)}>Abrir apoio de entrevista</a>
        </>}
      </article>
    </div>
  </section>;
}
