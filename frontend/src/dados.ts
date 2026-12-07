import type { Candidatura, Comunicacao, Pendencia } from './tipos';

export const origensCandidatura=[['LinkedIn','linkedin'],['Indeed','indeed'],['Google','google'],['Gupy','gupy'],['Sólides','solides'],['Vagas.com.br','vagas.com.br'],['Facebook','facebook'],['E-mail','email'],['Outro','outro']] as const;
export const nomesProcessos:Record<string,string>={aguardando:'Aguardando retorno',etapa:'Em etapa',negativa:'Negativa',congelada:'Congelado',contratada:'Contratação confirmada',desistencia:'Desistência',encerrada:'Encerramento administrativo'};
export const nomesEventos:Record<string,string>={tarefa_agendada:'Sincronização agendada',tarefa_concluida:'Tarefa concluída',lote_importacao:'Importação concluída',agenda_criada:'Compromisso criado',agenda_alterada:'Agenda atualizada',lembrete_disponivel:'Lembrete disponível',fonte_recuperada:'Fonte recuperada',backup_concluido:'Backup concluído',revisao_relevante:'Mensagem revisada',revisao_descartar:'Mensagem classificada',revisao_associar:'Associação registrada',revisao_desfazer:'Revisão desfeita',tarefa_falhou:'Retentativa agendada',tarefa_recuperada:'Tarefa recuperada'};

export function normalizar(texto:string){return texto.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR');}
export function chaveOrigemCandidatura(valor?:string|null){const origem=normalizar(valor||'');return origensCandidatura.find(([nome,chave])=>normalizar(nome)===origem||chave===origem)?.[1]||'';}
export function lerEvidencia(item:Candidatura):Record<string,string>{
  try{const valor=JSON.parse(item.evidencias);const resultado:Record<string,string>={};if(valor&&typeof valor==='object'&&!Array.isArray(valor))for(const [chave,conteudo] of Object.entries(valor))if(typeof conteudo==='string')resultado[chave]=conteudo;return resultado;}
  catch{return {};}
}
export function demonstracao(item:Candidatura){return !lerEvidencia(item).codigo&&/demonstra|demo|\be1\b/.test(normalizar(`${item.empresa} ${item.vaga} ${item.evidencias}`));}
export function origemCandidatura(item:Candidatura){const evidencia=lerEvidencia(item);return evidencia.origem||(evidencia.codigo?'Cérebro':demonstracao(item)?'Registro separado':'Outra origem');}
export function dataHumana(valor?:string|null, completa=false){
  if(!valor)return 'Não informada';
  const data=new Date(/^\d{4}-\d{2}-\d{2}$/.test(valor)?`${valor}T12:00:00Z`:valor);
  if(Number.isNaN(data.getTime()))return valor;
  return new Intl.DateTimeFormat('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',...(completa?{timeStyle:'short'}:{})}).format(data);
}
export function horaHumana(valor:string){return new Date(valor).toLocaleTimeString('pt-BR',{timeZone:'America/Sao_Paulo',hour:'2-digit',minute:'2-digit'});}
export function diaPaulista(valor:Date|string){return new Intl.DateTimeFormat('en-CA',{timeZone:'America/Sao_Paulo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(valor));}
export function diaValido(valor:string|null):valor is string{
  if(!valor||!/^\d{4}-\d{2}-\d{2}$/.test(valor))return false;
  const data=new Date(valor+'T12:00:00');
  return Number.isFinite(data.getTime())&&data.getFullYear()===Number(valor.slice(0,4))&&data.getMonth()+1===Number(valor.slice(5,7))&&data.getDate()===Number(valor.slice(8,10));
}
export function iniciais(texto:string){return texto.split(/\s+/).filter(Boolean).slice(0,2).map(t=>t[0]).join('').toUpperCase()||'—';}
export function encontrarPendencia(mensagem:Comunicacao,itens:Pendencia[]){
  const correspondentes=itens.filter(p=>p.tipo==='associacao_mensagem'&&p.descricao===`${mensagem.assunto} · ${mensagem.remetente||''}`);
  return correspondentes.length===1?correspondentes[0]:undefined;
}
export const processosEncerrados=new Set(['negativa','contratada','desistencia','congelada','encerrada']);
export function envioPendente(item:Candidatura){return ['em_revisao','pendente'].includes(item.situacao)&&!processosEncerrados.has(item.processo||'');}
export function situacaoEnvio(item:Candidatura){
 if(item.processo==='negativa')return 'Negativa registrada';
 if(item.processo==='contratada')return 'Contratação confirmada';
 if(item.processo==='desistencia')return 'Desistência registrada';
 if(item.processo==='congelada')return 'Processo congelado';
 if(item.processo==='encerrada')return 'Encerramento registrado';
 return item.situacao==='confirmada'?'Envio confirmado':item.situacao==='descoberta'?'Oportunidade registrada':'A confirmar';
}
