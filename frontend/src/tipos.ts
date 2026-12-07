export type SituacaoSistema = "operacional" | "degradada" | "indisponivel";

export interface ResumoPainel {
  prioridades: string[];
  entrevistas: string[];
  mensagens_importantes: number;
  pendencias: number;
  tarefas: number;
}

export interface Saude {
  situacao: SituacaoSistema;
  fontes: string;
}

export interface Pendencia {
  id: string;
  tipo: string;
  descricao: string;
  situacao: string;
  origem?: string;
  criado_em?: string;
  resolvido_em?: string;
}

export interface Comunicacao {
  id: string;
  assunto: string;
  remetente?: string;
  situacao?: string;
  criado_em?: string;
  conteudo?:string|null;
  candidaturas_ids?:string[];
  acompanhamento_situacao?:string|null;
  motivo_acompanhamento?:string|null;
}

export interface AgendaItem {
  detalhes_entrevista?:Record<string,string>;
  realizada_em?:string;
  candidatura_id?: string|null;
  empresa?:string;
  vaga?:string;
  id: string;
  titulo: string;
  inicio: string;
  fim: string;
  situacao: string;
  convite: string;
}

export interface PainelInicial {
  resumo: ResumoPainel;
  saude: Saude;
  pendencias: Pendencia[];
  comunicacoes: Comunicacao[];
  agenda: AgendaItem[];
  candidaturas: Candidatura[];
  operacao: Operacao;
  lembretes: Lembrete[];
  revisoes: Pendencia[];
  processos: Processo[];
  auditoria: EventoAuditoria[];
  tarefas: Tarefa[];
  avisos: string[];
}

export interface Candidatura { responsavel_acao?: string|null; prazo_acao?: string|null; proximo_passo?: string; id: string; empresa: string; vaga: string; situacao: string; evidencias: string; processo?: string; criado_em?: string; atualizado_em?: string }
export interface Operacao {
  situacao: SituacaoSistema;
  fontes: {tipo: string; situacao: string; ultima_sincronizacao: string | null; desatualizada: boolean}[];
  incidentes: {causa: string; detalhe_sanitizado: string; criado_em: string}[];
  ultimo_backup: string | null;
}
export interface Lembrete {id: string; titulo: string; antecedencia_minutos: number; instante: string}

export interface Processo {id: string; candidatura_id: string; situacao: string; etapa: string | null; criado_em: string; atualizado_em: string}
export interface EventoAuditoria {id:string; evento:string; ator:string; resultado:string; detalhe_sanitizado:string; criado_em:string}
export interface Tarefa {id:string; tipo:string; situacao:string; tentativas:number; atualizado_em:string; erro_sanitizado:string|null; acao?:string|null}
export type Area = 'terminal'|'fila'|'vaga'|'visao-geral'|'candidaturas'|'processos'|'mensagens'|'pendencias'|'agenda'|'saude'|'oportunidades'|'preparacao'|'ia-local'|'entrevista'|'estrategia';
