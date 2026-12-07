import {useEffect,useState} from 'react';
import type {Area} from './tipos';
import {haRascunhoProtegido,solicitarNavegacao} from './protecaoNavegacao';

export const areas:Area[]=['terminal','fila','vaga','visao-geral','candidaturas','processos','mensagens','pendencias','agenda','saude','oportunidades','preparacao','ia-local','entrevista','estrategia'];
function enderecoGestao(hash:string){
  if(!hash||hash==='#/')return '#/visao-geral';
  if(/^#\/?(?:fila|vaga|oportunidades|ensaios)(?:\?|$)/.test(hash))return '#/candidaturas';
  if(/^#\/?ia-local(?:\?|$)/.test(hash))return '#/saude';
  return hash;
}
export function usarNavegacao(){
  const [hash,setHash]=useState(()=>enderecoGestao(window.location.hash));
  useEffect(()=>{
    const indice=(estado:unknown)=>estado&&typeof estado==='object'&&'lunaIndiceV1' in estado&&typeof estado.lunaIndiceV1==='number'?estado.lunaIndiceV1:null;
    const marcar=(numero:number,destino=window.location.hash)=>window.history.replaceState({...window.history.state,lunaIndiceV1:numero},'',destino);
    let atual=indice(window.history.state)??0,ultimoHash='',retorno:(()=>void)|null=null,permitido:number|null=null;
    marcar(atual);
    const confirmar=(destino:string,numero:number)=>{atual=numero;marcar(numero,destino);setHash(destino);};
    const alterar=()=>{
      const hashAtual=window.location.hash;
      if(hashAtual===ultimoHash)return;
      ultimoHash=hashAtual;
      const destino=enderecoGestao(hashAtual),numero=indice(window.history.state)??atual+1;
      marcar(numero);
      if(retorno){const continuar=retorno;retorno=null;continuar();return;}
      if(permitido===numero){permitido=null;confirmar(destino,numero);return;}
      if(haRascunhoProtegido()&&numero!==atual){
        const deslocamento=numero-atual;
        // A travessia não é cancelável: restaurar a entrada antes de consultar
        // o titular preserva a tela, o rascunho e a pilha de Voltar/Avançar.
        retorno=()=>solicitarNavegacao(()=>{permitido=numero;window.history.go(deslocamento);});
        window.history.go(-deslocamento);return;
      }
      confirmar(destino,numero);
    };
    confirmar(enderecoGestao(window.location.hash),atual);ultimoHash=window.location.hash;
    window.addEventListener('popstate',alterar);window.addEventListener('hashchange',alterar);
    return()=>{window.removeEventListener('popstate',alterar);window.removeEventListener('hashchange',alterar);};
  },[]);
  const [caminho,consulta='']=hash.replace(/^#\/?/,'').split('?');
  const area=areas.includes(caminho as Area)?caminho as Area:'visao-geral';
  const filtros=new URLSearchParams(consulta);
  function alterar(chave:string,valor:string){
    const proximos=new URLSearchParams(window.location.hash.split('?')[1]||'');
    if(valor)proximos.set(chave,valor);else proximos.delete(chave);
    if(!['pagina','selecionado'].includes(chave))proximos.delete('pagina');
    const destino=`#/${area}${proximos.size?'?'+proximos.toString():''}`;
    solicitarNavegacao(()=>{window.history.replaceState(window.history.state,'',destino);setHash(destino);});
  }
  return {area,filtros,alterar,endereco:hash};
}
export type Filtros=ReturnType<typeof usarNavegacao>;
