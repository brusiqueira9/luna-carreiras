import type { AgendaItem, Comunicacao, PainelInicial, Pendencia, ResumoPainel, Saude, Candidatura, Operacao, Lembrete, Processo, EventoAuditoria, Tarefa } from "./tipos";

export async function obterJson<T>(caminho: string): Promise<T> {
  const resposta = await fetch(caminho, { headers: { Accept: "application/json" }, cache: "no-store", signal: AbortSignal.timeout(15000) });
  if (!resposta.ok) throw new Error(`Falha ao consultar ${caminho}: ${resposta.status}`);
  return (await resposta.json()) as T;
}

export function prefixoAplicacao(): string {
  return window.location.pathname.startsWith("/luna-carreiras") ? "/luna-carreiras" : "";
}

export async function carregarPainel(): Promise<PainelInicial> {
  const prefixo = prefixoAplicacao();
  const avisos: string[]=[];
  async function auxiliar<T>(rota:string, reserva:T):Promise<T> {
    try{return await obterJson<T>(`${prefixo}/api/${rota}`);}
    catch {avisos.push(rota);return reserva;}
  }
  const [resumo, saude, pendencias, comunicacoes, agenda, candidaturas, operacao, lembretes, revisoes, processos, auditoria, tarefas] = await Promise.all([
    auxiliar<ResumoPainel>('painel/resumo',{prioridades:[],entrevistas:[],mensagens_importantes:0,pendencias:0,tarefas:0}),
    auxiliar<Saude>('saude',{situacao:'indisponivel',fontes:'Consulta indisponível'}),
    auxiliar<{ itens: Pendencia[] }>('pendencias',{itens:[]}),
    auxiliar<{ itens: Comunicacao[] }>('comunicacoes',{itens:[]}),
    auxiliar<{ itens: AgendaItem[] }>('agenda',{itens:[]}),
    obterJson<{ itens: Candidatura[] }>(`${prefixo}/api/candidaturas`),
    auxiliar<Operacao>('operacao',{situacao:'indisponivel',fontes:[],incidentes:[],ultimo_backup:null}),
    auxiliar<{ itens: Lembrete[] }>('lembretes',{itens:[]}),
    auxiliar<{ itens: Pendencia[] }>('revisoes',{itens:[]}),
    auxiliar<{itens:Processo[]}>('processos-seletivos',{itens:[]}),
    auxiliar<{itens:EventoAuditoria[]}>('auditoria',{itens:[]}),
    auxiliar<{itens:Tarefa[]}>('tarefas',{itens:[]}),
  ]);
  return { resumo, saude, pendencias: pendencias.itens, comunicacoes: comunicacoes.itens, agenda: agenda.itens,
    candidaturas: candidaturas.itens, operacao, lembretes: lembretes.itens, revisoes: revisoes.itens,
    processos:processos.itens,auditoria:auditoria.itens,tarefas:tarefas.itens,avisos };
}

let sessao: string | undefined;
export async function executarComando(caminho: string, dados: Record<string, unknown>) {
  const prefixo=prefixoAplicacao();
  if (!sessao) sessao=(await obterJson<{csrf:string}>(`${prefixo}/api/sessao`)).csrf;
  const resposta=await fetch(`${prefixo}/api/painel/${caminho}`, {method:"POST",credentials:"same-origin",
    headers:{"Content-Type":"application/json","X-Luna-CSRF":sessao},body:JSON.stringify(dados),signal:AbortSignal.timeout(15000)});
  const resultado=await resposta.json();
  if (!resposta.ok) { if(resposta.status===403)sessao=undefined; throw Object.assign(new Error(resultado.erro || "A operação não foi concluída."),{status:resposta.status}); }
  return resultado;
}

export async function obterArquivo(caminho: string, dados: Record<string, unknown>): Promise<Blob> {
  const prefixo=prefixoAplicacao();
  if (!sessao) sessao=(await obterJson<{csrf:string}>(`${prefixo}/api/sessao`)).csrf;
  const resposta=await fetch(`${prefixo}/api/painel/${caminho}`, {method:"POST",credentials:"same-origin",
    headers:{"Content-Type":"application/json","X-Luna-CSRF":sessao},body:JSON.stringify(dados),signal:AbortSignal.timeout(30000)});
  if (!resposta.ok) {
    let mensagem="Não foi possível abrir o arquivo.";
    try { const resultado=await resposta.json() as {erro?:string}; mensagem=resultado.erro||mensagem; } catch { /* resposta binária ou vazia */ }
    if (resposta.status===403)sessao=undefined;
    throw new Error(mensagem);
  }
  return await resposta.blob();
}

export async function enviarArquivo(caminho: string, arquivo: File): Promise<Record<string, unknown>> {
  const prefixo=prefixoAplicacao();
  if (!sessao) sessao=(await obterJson<{csrf:string}>(`${prefixo}/api/sessao`)).csrf;
  const resposta=await fetch(`${prefixo}/api/painel/${caminho}`, {method:"POST",credentials:"same-origin",
    headers:{"Content-Type":"application/pdf","X-Luna-CSRF":sessao},body:arquivo,signal:AbortSignal.timeout(30000)});
  const resultado=await resposta.json() as Record<string, unknown>;
  if (!resposta.ok) { if(resposta.status===403)sessao=undefined; throw Object.assign(new Error(String(resultado.erro||"Não foi possível anexar o currículo.")),{status:resposta.status}); }
  return resultado;
}
