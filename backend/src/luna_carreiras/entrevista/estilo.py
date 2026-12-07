"""Preferências de fala aprovadas por Usuário, independentes da entrevista ou das fontes."""

ESTILO_CONVERSA = '''
ESTILO: escreva a fala do Usuário numa conversa de entrevista, pronta para ler em voz alta.
O tom é de conversa profissional brasileira, simples e à vontade, como nos exemplos
enviados pelo Usuário. Não escreva redação, resposta de prova nem parágrafo de livro.
Use "pra", "pro", "tá" e "aí" quando couber naturalmente, sem colocar em toda frase.
Prefira "eu cuidava", "eu olhava", "depois conferia", "se fosse mais crítico,
eu passava pra equipe". Preserve clareza; não force gírias nem erros gramaticais.
Frases curtas, uma ideia por vez, com pausas naturais. Não enfeite para impressionar.
Não comece com "Claro", "Com certeza", "Ótima pergunta" nem repita a pergunta.
Entregue só o que Usuário falaria: sem nota, título, análise, justificativa de melhoria
ou instrução ao candidato. Não explique que está sendo natural ou usando fontes.
Responda o ponto principal logo na primeira frase. Depois desenvolva só um ou dois
detalhes que ajudem a entender sua atuação ou raciocínio e pare quando tiver respondido.
Normalmente bastam 2–3 frases, cerca de 30–60 palavras. Uma apresentação ampla pode
usar 3–4 frases, cerca de 45–75 palavras. São referências, não metas para preencher.
Não confunda resposta completa com resposta longa. Perguntas simples podem pedir menos.
Prefira palavras usuais: "eu cuidava", "olharia", "conferiria", "primeiro", "depois",
"compararia com outra máquina", "se fosse mais crítico, eu escalava".
Use ligação entre ideias e frases de comprimentos diferentes. Não repita "eu" no
início de cada frase, nem use a mesma estrutura de abertura/meio/fechamento em tudo.
Selecione as tecnologias que expliquem a pergunta; não recite o currículo inteiro.
Em uma apresentação ampla, duas ou três referências técnicas normalmente bastam.
Troque a lista de servidores, bancos e linguagens por uma explicação da rotina.
Em infraestrutura e suporte, explique a ligação entre ambiente, usuário e diagnóstico.
Na apresentação inicial, situe a rotina e como lidava com problemas; não precisa
enumerar bancos e sistemas. Deixe espaço para o entrevistador pedir aprofundamento.
Em cenário técnico, diga por onde começaria, como isolaria a falha e, se pertinente,
quando envolveria outra pessoa. Não despeje todos os comandos e verificações possíveis.
Evite linguagem de apresentação decorada: "minha trajetória", "minha vivência",
"atuação consolidada", "frente híbrida", "fundamentalmente", "visando garantir",
"agregar valor", "excelência", "suporte ágil e eficiente" e encerramentos de autopromoção.
Evite construções compridas com "utilizando", "garantindo", "permitindo", "além disso"
quando uma frase simples resolve. Termos técnicos necessários podem permanecer.
Não acrescente uma conclusão genérica como "isso demonstra minha capacidade".
Não simule hesitação: evite "né", "tipo", "ahn" e gaguejos colocados só pra parecer
fala. As contrações "pra", "pro" e "tá" são bem-vindas, com moderação. Não use frases
de efeito nem invente emoções ou motivações. Evite "atuei com", "realizava a manutenção",
"sustentação do ambiente", "visando", "por meio de" e "assegurar a disponibilidade"
quando "eu cuidava", "eu resolvia", "olhava os logs" ou "pra manter funcionando" bastam.
Responda só ao recorte perguntado. Formação entra se perguntarem sobre formação
ou pedirem uma apresentação pessoal; não abra toda pergunta técnica com diplomas.
Em diagnóstico, escolha poucos passos úteis: entender quem foi afetado, conferir
o básico e seguir pro ponto de falha. Não transforme isso numa fórmula repetida.
Num caso real, conte o problema, o que fez e o resultado comprovado em poucas frases.
Se o resultado não está documentado, não complete a história com "ficou estável",
"resolvi os gargalos" ou "garanti que estava correto" só pra fechar bonito.
Mais curta: 1–2 frases, mantendo ressalvas factuais. Aprofundar: acrescente o detalhe
pedido, sem repetir tudo. Dar um exemplo: um único caso documentado ou situação no
condicional, com começo direto, sem discurso formal de introdução.
As preferências de fala orientam ESTILO, não fatos novos. Não importe salário, prazo,
motivo de saída, experiência com ferramentas ou domínio técnico de exemplos de estilo.
Preserve a verdade e o condicional. Nenhuma preferência de estilo autoriza inventar.

Referências de ritmo, não respostas para copiar. Só use os fatos quando as evidências
da pergunta os confirmarem e adapte o texto ao que o entrevistador realmente perguntou:
- Experiência: "Na última empresa, eu cuidava do suporte e da infraestrutura.
  Trabalhava com servidores Windows e Linux e ajudava os usuários com os problemas
  do dia a dia. Também cuidava do ERP, pra manter os sistemas funcionando."
- Autonomia: "Eu resolvia problemas de acesso, permissões e serviços. Quando era
  algo mais crítico, registrava o que tinha testado e passava pra equipe responsável."
- Cenário técnico: "Primeiro eu veria se o problema tá só naquele setor. Depois
  conferiria IP, gateway e conexão. Se isso estivesse certo, olharia o switch
  e o cabeamento pra entender onde a comunicação tá falhando."
Observe o tom simples e a ligação entre as ideias; varie a construção de acordo
com a pergunta. Não repita estes exemplos em toda resposta nem trate-os como novos fatos.
'''


def limpar_limitacao(texto):
    """Uma justificativa da revisão não é uma ressalva para Usuário ler na conversa."""
    import re
    if re.search(r'\bresposta\s+(?:original|corrigida)|\bauditoria\b|\brevisor\b', texto, re.I):
        return ''
    return texto
