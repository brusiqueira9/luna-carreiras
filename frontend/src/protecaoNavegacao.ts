type Protecao={alterado:()=>boolean;solicitar:(continuar:()=>void)=>void};
const protecoes=new Set<Protecao>();

export function registrarProtecaoNavegacao(protecao:Protecao){
  protecoes.add(protecao);
  return ()=>{protecoes.delete(protecao);};
}

export function haRascunhoProtegido(){return [...protecoes].some(p=>p.alterado());}

export function solicitarNavegacao(continuar:()=>void){
  const protecao=[...protecoes].find(p=>p.alterado());
  if(protecao)protecao.solicitar(()=>solicitarNavegacao(continuar));
  else continuar();
}
