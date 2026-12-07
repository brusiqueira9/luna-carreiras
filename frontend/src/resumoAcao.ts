import {processosEncerrados} from './dados.ts';
type EventoAcao={revertido:boolean;compensacao_de?:string|null;criado_em:string;dados:Record<string,string>};
type EntrevistaAcao={inicio:string;fim:string;situacao:string;detalhes_entrevista?:{tipo_compromisso?:string}};
export type LeituraAcoes={eventos:EventoAcao[];agenda:EntrevistaAcao[]};
export type ResumoAcao={proximoPasso:string;data?:string;responsavel?:string;prazo?:string;ultimoRegistro?:string;indisponivel?:boolean};

export function rotuloAcao(responsavel:string|null|undefined,prazo:string|null|undefined,hoje:string){
 const partes:string[]=[];
 if(responsavel==='titular')partes.push('Depende de mim');
 if(responsavel==='empresa')partes.push('Aguardando a empresa');
 if(prazo){
  const data=prazo.split('-').reverse().join('/');
  partes.push(prazo<hoje?'Vencida em '+data:prazo===hoje?'Prazo hoje':'Prazo em '+data);
 }
 return partes.join(' · ');
}

export function resumirAcao(processo:string|null|undefined,dados:LeituraAcoes,agora=Date.now()):ResumoAcao {
 const eventos=[...dados.eventos].reverse().filter(e=>!e.revertido&&!e.compensacao_de);
 const ultimoRegistro=eventos[0]?.criado_em;
 if(processosEncerrados.has(processo||''))return {proximoPasso:'Consultar histórico',ultimoRegistro};
 const proximo=eventos.find(e=>e.dados.proximo_passo?.trim());
 const entrevista=dados.agenda.filter(a=>!['cancelado','realizado'].includes(a.situacao)
   &&(!a.detalhes_entrevista?.tipo_compromisso||a.detalhes_entrevista.tipo_compromisso==='entrevista')
   &&Date.parse(a.fim)>=agora).sort((a,b)=>a.inicio.localeCompare(b.inicio))[0];
 return {responsavel:proximo?.dados.responsavel_acao,prazo:proximo?.dados.prazo_acao,proximoPasso:proximo?.dados.proximo_passo||(entrevista?'Preparar entrevista':processo==='aguardando'?'Aguardar retorno da empresa':'Definir próximo passo'),data:entrevista?.inicio,ultimoRegistro};
}
