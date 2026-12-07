import {useCallback,useEffect,useState} from 'react';
import {obterJson,prefixoAplicacao,executarComando} from '../cliente';

export interface Evidencia {id?:string;texto?:string;natureza?:string;caminho?:string;origem_id?:string;versao?:string;url?:string;}
export interface Dimensao {nome:string;peso:number;minimo:number;maximo:number;justificativa:string;evidencias:Evidencia[];}
export interface Avaliacao {minimo:number;maximo:number;classe_score:string;classe_aderencia:string;acesso_humano:string;familia:string;regional:boolean;dimensoes:Dimensao[];incertezas:string[];impedimentos:string[];requisitos:{requisito:string;obrigatorio:boolean;atendido:boolean;evidencias:Evidencia[]}[];}
export interface Oportunidade {id:string;url_canonica:string;fonte:string;empresa:string;titulo:string;descricao:string;cidade?:string;modalidade?:string;regime?:string;publicada_em?:string;valida_ate?:string;verificada_em:string;estado:string;curadoria:string;detalhes:Avaliacao;candidaturas_relacionadas:number;selecao_sete_dias?:boolean;selecao_nacional?:{elegivel:boolean;nacional_confirmada:boolean;nota_minima:number;motivos:string[]};publicacao?:{original?:string;precisao:string;situacao:string;dia?:string;em_7_dias:boolean};}
export interface Resposta {pergunta:string;resposta:string|null;compacto?:string;situacao?:string;evidencias:Evidencia[];palavras_chave?:string;}
export interface Preparacao {id:string;tipo:string;empresa:string;titulo:string;oportunidade_id:string;versao:number;situacao:string;criado_em:string;hash_artefato:string;fontes:Evidencia[];conteudo:{resumo?:string;rh?:Resposta[];tecnica?:Resposta[];respostas?:Resposta[];perguntas_ao_recrutador?:string[];casos_documentados?:Evidencia[];lacunas?:string[];incertezas?:string[];mapeamento?:{texto_curriculo:string;evidencia:Evidencia}[];apoio_ia?:{modelo?:string;situacao?:string;evidencias?:Evidencia[]};validacao?:Record<string,unknown>};}
export interface Modelo {modelo:string;selecionado:boolean;metricas:Record<string,unknown>;}
export interface Estado {perfil:{pronto:boolean;documentos?:number;evidencias?:number;motivo?:string};fontes:{nome:string;url:string}[];ultima_coleta:{oportunidades?:number;novas?:number;fontes?:{fonte:string;situacao:string;vagas?:number}[]};modelos:Modelo[];tarefas:{id:string;situacao:string;acao:string}[];estilo:string;janela_automatica:string;}
export const api=(rota:string)=>prefixoAplicacao()+'/api/inteligencia/'+rota;
export const ler=<T,>(rota:string)=>obterJson<T>(api(rota));
export const data=(valor?:string)=>valor?new Date(valor).toLocaleDateString('pt-BR',{timeZone:'UTC'}):'Não informado';
export function dataPublicacao(o:Oportunidade){const p=o.publicacao;if(!p)return data(o.publicada_em);if(p.situacao==='publicacao_original_a_confirmar')return 'Da empresa a confirmar · agregador: '+data(p.dia);return p.dia?data(p.dia)+(p.precisao==='dia'?' · sem horário informado':p.precisao==='hora_sem_fuso'?' · fuso não informado':''):'A confirmar';}
export const normalizar=(s:string)=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
export const tipos:Record<string,string>={curriculo:'Currículo',entrevista:'Entrevista',formulario:'Formulário'};
export function usarDados<T>(rota:string){
 const [dados,setDados]=useState<T|null>(null),[erro,setErro]=useState('');
 const atualizar=useCallback(async()=>{try{setDados(await ler<T>(rota));setErro('');}catch{setErro('Não foi possível consultar esta área. Tente atualizar; os dados anteriores foram preservados.');}},[rota]);
 useEffect(()=>{void atualizar();const id=setInterval(()=>{if(document.visibilityState==='visible')void atualizar();},5000);return()=>clearInterval(id);},[atualizar]);
 return {dados,erro,atualizar};
}
export async function comandar(acao:string,dados:Record<string,unknown>){return executarComando('inteligencia/'+acao,{chave:'e2-painel-'+crypto.randomUUID(),...dados});}
