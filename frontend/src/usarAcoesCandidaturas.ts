import {useEffect,useState} from 'react';
import {obterJson,prefixoAplicacao} from './cliente';
import type {Candidatura} from './tipos';

import {resumirAcao,type LeituraAcoes,type ResumoAcao} from './resumoAcao';
export type {ResumoAcao} from './resumoAcao';
const consultas=new Map<string,{instante:number;promessa:Promise<ResumoAcao>}>();

function consultar(candidatura:Candidatura,versao:string){
 const chave=candidatura.id+':'+versao;
 const anterior=consultas.get(chave);
 if(anterior&&Date.now()-anterior.instante<60000)return anterior.promessa;
 const promessa=obterJson<LeituraAcoes>(prefixoAplicacao()+'/api/acompanhamento?candidatura_id='+encodeURIComponent(candidatura.id)).then(dados=>{
  return resumirAcao(candidatura.processo,dados);
 });
 consultas.set(chave,{instante:Date.now(),promessa});
 // O cache conserva somente consultas recentes; não persiste conteúdo profissional no navegador.
 if(consultas.size>250)for(const [id,consulta] of consultas)if(Date.now()-consulta.instante>60000)consultas.delete(id);
 return promessa;
}

export function usarAcoesCandidaturas(candidaturas:Candidatura[],versao=''){
 const [resumos,setResumos]=useState<Record<string,ResumoAcao>>({});
 const identidades=candidaturas.map(c=>c.id).join('|');
 useEffect(()=>{
  let ativo=true,indice=0;
  const lista=[...candidaturas];
  async function proxima(){
   while(ativo&&indice<lista.length){
    const item=lista[indice++];
    let resumo:ResumoAcao;
    try{resumo=await consultar(item,versao);}catch{resumo={proximoPasso:'Consultar acompanhamento',indisponivel:true};}
    if(ativo)setResumos(anteriores=>({...anteriores,[item.id]:resumo}));
   }
  }
  // Limita consultas simultâneas sem fazer a lista aguardar cada ficha em sequência.
  void Promise.all(Array.from({length:Math.min(4,lista.length)},proxima));
  return()=>{ativo=false;};
 },[identidades,versao]);
 return resumos;
}
