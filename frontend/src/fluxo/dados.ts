import {useCallback,useEffect,useState} from 'react';
import {usarDados,ler,comandar,type Oportunidade,type Preparacao,type Estado} from '../inteligencia/dados';

export const etapas=['analise','decisao','curriculo','candidatar','entrevista'] as const;
export type Etapa=typeof etapas[number];
export interface Ensaio {id:string;oportunidade_id:string;curadoria:string;material_revisado:boolean;}
export function etapaLembrada(id:string,ensaio=''):Etapa{try{const e=localStorage.getItem('luna-carreiras.etapa.'+(ensaio||'pessoal')+'.'+id);return etapas.includes(e as Etapa)?e as Etapa:'analise';}catch{return 'analise';}}
export function enderecoVaga(id:string,etapa?:Etapa,ensaio=''){if(!etapa){try{const ultimo=sessionStorage.getItem('luna-carreiras.vaga.'+(ensaio||'pessoal')+'.'+id);if(ultimo)return ultimo;}catch{}}return '#/vaga?'+new URLSearchParams({id,etapa:etapa||etapaLembrada(id,ensaio),...(ensaio?{ensaio}:{})});}
export function enderecoFila(ensaio=''){try{const ultimo=sessionStorage.getItem('luna-carreiras.fila.'+(ensaio||'pessoal'));if(ultimo&&(new URLSearchParams(ultimo.split('?')[1]||'').get('ensaio')||'')===ensaio)return ultimo;}catch{}return '#/fila'+(ensaio?'?ensaio='+ensaio:'');}
export function materialRecente(materiais:Preparacao[],id:string,tipo:string){return materiais.filter(p=>p.oportunidade_id===id&&p.tipo===tipo).sort((a,b)=>b.versao-a.versao)[0];}
export function usarCarreira(ensaioId:string){
 const oportunidades=usarDados<{itens:Oportunidade[]}>('oportunidades'),materiais=usarDados<{itens:Preparacao[]}>('preparacoes'),estado=usarDados<Estado>('estado');
 const [ensaio,setEnsaio]=useState<Ensaio|null>(null),[erroEnsaio,setErroEnsaio]=useState('');
 const atualizarEnsaio=useCallback(async()=>{if(!ensaioId){setEnsaio(null);setErroEnsaio('');return;}try{setEnsaio(await ler<Ensaio>('ensaios/'+ensaioId));setErroEnsaio('');}catch{setEnsaio(null);setErroEnsaio('O teste não está disponível. As decisões estão bloqueadas para preservar seus registros.');}},[ensaioId]);
 useEffect(()=>{void atualizarEnsaio();},[atualizarEnsaio]);
 const itens=(oportunidades.dados?.itens||[]).map(o=>ensaio?.oportunidade_id===o.id?{...o,curadoria:ensaio.curadoria}:o);
 const atualizar=async()=>{await Promise.all([oportunidades.atualizar(),materiais.atualizar(),estado.atualizar(),atualizarEnsaio()]);};
 async function decidir(id:string,situacao:string){if(ensaioId&&!ensaio)throw new Error('Teste indisponível. Nenhuma decisão real foi aplicada.');await comandar('curadoria',{id,situacao,...(ensaioId?{ensaio:ensaioId}:{})});await atualizar();}
 async function preparar(id:string,tipo:string,ajustes?:unknown,base_id?:string){
  if(ensaioId&&ajustes)throw new Error('O teste permite conferir a prévia sem alterar seus materiais.');
  const resposta=await comandar('preparar',{oportunidade_id:id,tipo,reutilizar:true,...(ajustes?{ajustes,base_id}:{})});
  if(resposta.preparacao_id){await atualizar();return;}
  // O comando explícito só cria o que falta; recarga e troca de etapa são leituras.
  for(let tentativa=0;tentativa<70;tentativa++){
   await new Promise(r=>setTimeout(r,2000));
   const tarefa=await ler<{situacao:string;resultado?:{erro?:string}}>('tarefas/'+resposta.id);
   if(tarefa.situacao==='concluida'){await atualizar();return;}
   if(tarefa.situacao==='falha')throw new Error('O material não ficou pronto. Consulte as pendências em Mais opções e tente novamente.');
  }
  throw new Error('O preparo continua em segundo plano. Você pode voltar à fila; o resultado aparecerá aqui.');
 }
 async function revisar(id:string){if(ensaioId&&!ensaio)throw new Error('Teste indisponível.');await comandar('revisar',{id,...(ensaioId?{ensaio:ensaioId}:{})});await atualizar();}
 return {itens,materiais:materiais.dados?.itens||[],estado:estado.dados,ensaio,ensaioId,
  carregando:!oportunidades.dados||!materiais.dados,erro:erroEnsaio||oportunidades.erro||materiais.erro,
  bloqueado:!!ensaioId&&!ensaio,decidir,preparar,revisar,atualizar};
}
export type Carreira=ReturnType<typeof usarCarreira>;
