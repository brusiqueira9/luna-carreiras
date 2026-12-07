import {useRef,useState} from 'react';
import {executarComando} from './cliente';
type Pedido={caminho:string;corpo:Record<string,unknown>;aceito:boolean;resultado?:Record<string,unknown>};
function ler(chave:string):Pedido|null{try{const p=JSON.parse(sessionStorage.getItem(chave)||'null');return p&&['acompanhamento','acompanhamento/entrevista','agenda'].includes(p.caminho)&&typeof p.corpo?.chave==='string'&&typeof p.aceito==='boolean'?p:null;}catch{return null;}}
export function usarComandoPendente(chave:string,concluir:(pedido:Pedido)=>Promise<void>){
 const trava=useRef(false);
 const [pedido,setPedido]=useState<Pedido|null>(()=>ler(chave)),[ocupado,setOcupado]=useState(false),[erro,setErro]=useState('');
 function guardar(p:Pedido|null){setPedido(p);try{if(p)sessionStorage.setItem(chave,JSON.stringify(p));else sessionStorage.removeItem(chave);}catch{}}
 async function executar(p:Pedido){
  if(trava.current)return;trava.current=true;setOcupado(true);setErro('');guardar(p);
  try{if(!p.aceito){const resultado=await executarComando(p.caminho,p.corpo);p={...p,aceito:true,resultado};guardar(p);}await concluir(p);guardar(null);}
  catch(e){if(e&&typeof e==='object'&&'status' in e&&(e.status===400||e.status===403||e.status===409)){guardar(null);setErro(e instanceof Error?e.message:'Confira os dados e tente novamente.');}else setErro(p.aceito?'O registro foi aceito. A consulta atualizada está pendente; retome a conferência.':'Não foi possível confirmar o resultado. Confira esta tentativa antes de registrar outra.');}
  finally{trava.current=false;setOcupado(false);}
 }
 return {pedido,ocupado,erro,salvar:(caminho:string,corpo:Record<string,unknown>)=>executar(pedido||{caminho,corpo:{...corpo,chave:crypto.randomUUID()},aceito:false}),recuperar:()=>pedido&&executar(pedido)};
}
