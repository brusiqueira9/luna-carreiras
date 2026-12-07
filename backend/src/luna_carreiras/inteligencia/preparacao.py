"""Preparacoes a partir de fatos citados; nenhum envio e nenhum fato aprendido."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import re

from bs4 import BeautifulSoup

from luna_carreiras.inteligencia.perfil import (PerfilComprovado, CAMINHO_MODELO, CAMINHO_COMPETENCIAS,
    CAMINHO_PROTOCOLO, CAMINHO_FORMACAO, CAMINHO_BASES, normalizar)
from luna_carreiras.inteligencia.pontuacao import TERMOS

VERBOS = {"Administrar":"Administrei", "Integrar":"Integrei", "Desenvolver":"Desenvolvi",
    "Monitorar":"Monitorei", "Manter":"Mantive", "Solucionar":"Solucionei", "Apoiar":"Apoiei",
    "Prestar":"Prestei", "Executar":"Executei", "Participar":"Participei", "Contribuir":"Contribuí",
    "Diagnosticar":"Diagnostiquei", "Realizar":"Realizei", "Atender":"Atendi"}


def primeira_pessoa(texto: str) -> str:
    for verbo, passado in VERBOS.items():
        if texto.startswith(verbo + " "):
            return passado + texto[len(verbo):].rstrip(";.") + "."
    return texto.rstrip(";.") + "."


def _ordenar(itens, vaga):
    requisitos = (vaga.get("detalhes") or {}).get("requisitos", [])
    termos = [t for r in requisitos if r.get("atendido") for t in TERMOS.get(r["requisito"], ())]
    prioridades=vaga.get('_evidencias_prioritarias',[])
    return sorted(itens, key=lambda e: (-sum(t in normalizar(e.texto) for t in termos),prioridades.index(e.id) if e.id in prioridades else 99))


def _fontes_resposta(perfil, evidencias):
    return [e.publico() for e in evidencias]


def validar_ajustes(perfil,ajustes):
    if not isinstance(ajustes,dict) or set(ajustes)-{'resumo','itens'}:
        raise ValueError('Ajustes inválidos.')
    resumo=ajustes.get('resumo','')
    if not isinstance(resumo,str) or not any(r.startswith(resumo.rstrip(' .')) and len(resumo)>40 for r in perfil.resumos.values()):
        raise ValueError('O resumo deve preservar um texto profissional comprovado.')
    itens=ajustes.get('itens',[])
    if not isinstance(itens,list) or not 3<=len(itens)<=15:raise ValueError('Selecione as atribuições comprovadas.')
    fontes={e.id:e for lista in perfil.atribuicoes.values() for e in lista}
    vistos=set()
    for item in itens:
        if not isinstance(item,dict) or set(item)!={'id','texto'}:raise ValueError('Atribuição inválida.')
        eid=item['id'];texto=item['texto']
        if eid not in fontes or eid in vistos or not isinstance(texto,str):raise ValueError('Fonte inválida.')
        original=fontes[eid].texto.rstrip(';. ');novo=texto.rstrip(';. ')
        if (novo!=original and len(novo)<25) or not original.startswith(novo) or (len(novo)<len(original) and original[len(novo)] not in ' ,;.'):
            raise ValueError('Encurte a redação comprovada sem acrescentar ou substituir fatos.')
        vistos.add(eid)
    for lista in perfil.atribuicoes.values():
        if not any(e.id in vistos for e in lista):raise ValueError('Preserve os três vínculos profissionais.')
    return ajustes


def preparar_curriculo(vaga: dict, perfil: PerfilComprovado, ajustes=None) -> tuple[dict, str, bytes]:
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher
    from pypdf import PdfReader

    class RecursoPrivado(URLFetcher):
        def fetch(self, url, headers=None):
            if not url.startswith(("data:image/png;", "data:image/jpeg;", "data:image/svg+xml;")) or len(url)>1_500_000:
                raise ValueError("Currículo não carrega rede, arquivos locais ou recursos externos.")
            return super().fetch(url,headers)
    recurso_privado=RecursoPrivado(allowed_protocols={'data'},allow_redirects=False,fail_on_errors=True)

    if ajustes is not None:validar_ajustes(perfil,ajustes)
    original = perfil.documentos[CAMINHO_MODELO]["conteudo"]
    pagina = BeautifulSoup(original, "html.parser")
    for elemento in pagina.select("script,iframe,form,.editor-tools,link,object,embed,base"):
        elemento.decompose()
    for elemento in pagina.find_all(True):
        for atributo in list(elemento.attrs):
            if atributo.lower().startswith("on") or atributo in {"contenteditable", "srcdoc"}:
                del elemento[atributo]
        if elemento.has_attr("href") and not str(elemento["href"]).startswith(("https://", "mailto:", "tel:")):
            del elemento["href"]
        if elemento.name == "img" and not str(elemento.get("src", "")).startswith("data:image/"):
            raise ValueError("Modelo oficial tem imagem externa; revisar antes de gerar.")
    familia = vaga["detalhes"]["familia"]
    resumo = pagina.select_one("p.resumo")
    if resumo is None:
        raise ValueError("Layout oficial mudou; não substituir por um currículo genérico.")
    texto_resumo=ajustes['resumo'] if ajustes is not None else perfil.resumo(familia)
    resumo.string = texto_resumo
    especialidades = pagina.select_one(".especialidades")
    if especialidades:
        especialidades.string = familia.replace("/", " · ")
    mapeamento = []
    selecoes = []
    for artigo in pagina.find_all("article"):
        titulo = artigo.find("h3")
        if not titulo:
            continue
        cargo = next((c for c in perfil.atribuicoes if normalizar(titulo.get_text()).strip() in normalizar(c)), None)
        if not cargo:
            continue
        lista = artigo.find("ul")
        if lista is None:
            raise ValueError("Seção de experiência sem lista no layout oficial.")
        itens = _ordenar(perfil.atribuicoes[cargo], vaga)
        if ajustes is not None:
            por_id={e.id:e for e in itens}
            itens=[por_id[i['id']] for i in ajustes['itens'] if i['id'] in por_id]
        quantidade = 6 if "analista" in normalizar(cargo) else 3
        selecoes.append((lista, itens if ajustes is not None else itens[:quantidade]))
    if len(selecoes) != 3:
        raise ValueError("Os três vínculos originais precisam ser preservados.")
    estilo_previa=pagina.new_tag('style')
    estilo_previa.string='@media screen {body {margin:0;box-shadow:none;}}'
    pagina.head.append(estilo_previa)
    # Condensa redacao aprovada antes de qualquer tentativa de alterar tipografia.
    documento = None
    for limite in ((100000,) if ajustes is not None else (220, 170, 145, 120, 100)):
        mapeamento = []
        for lista, itens_originais in selecoes:
            itens=itens_originais[:5] if limite<=120 and len(itens_originais)>5 else itens_originais
            lista.clear()
            for evidencia in itens:
                texto = evidencia.texto
                if ajustes is not None: texto=next(i['texto'] for i in ajustes['itens'] if i['id']==evidencia.id).rstrip(';. ')+';'
                if len(texto)>limite:
                    partes = texto.rstrip(";.").split(", ")
                    while len(", ".join(partes))>limite and len(partes)>1:
                        partes.pop()
                    texto = ", ".join(partes).rstrip(";.") + ";"
                item = pagina.new_tag("li")
                item.string = texto
                lista.append(item)
                mapeamento.append({"texto_curriculo":texto, "evidencia":evidencia.publico()})
        html = str(pagina)
        documento = HTML(string=html, url_fetcher=recurso_privado).render()
        if len(documento.pages)==1:
            break
    if documento is None or len(documento.pages)!=1:
        raise ValueError("O currículo não coube em uma página sem alterar o layout; revisão humana necessária.")
    pdf = documento.write_pdf()
    leitor = PdfReader(BytesIO(pdf))
    texto_pdf = "\n".join(p.extract_text() or "" for p in leitor.pages)
    for palavra in ("experiência", "Formação", "Suporte"):
        if palavra.casefold() not in texto_pdf.casefold():
            raise ValueError("PDF sem texto pesquisável ou com conteúdo divergente.")
    superficie = texto_pdf + str(leitor.metadata or {})
    for p in leitor.pages:
        for referencia in p.get("/Annots", []):
            anotacao = referencia.get_object()
            superficie += str(anotacao.get("/A", {}))
    if any(t in superficie for t in ("file:", "Meu Drive", "luna-knowledge-base", "�")) or leitor.attachments:
        raise ValueError("PDF contém referência interna, anexo ou codificação inválida.")
    largura, altura = float(leitor.pages[0].mediabox.width), float(leitor.pages[0].mediabox.height)
    if not (594 <= largura <= 597 and 841 <= altura <= 844):
        raise ValueError("Artefato precisa ser A4.")
    conteudo = {"titulo": "Currículo personalizado para revisão", "familia":familia,
        "empresa":vaga["empresa"], "vaga":vaga["titulo"], "resumo":texto_resumo,"edicao_humana":ajustes is not None,
        "mapeamento":mapeamento, "lacunas":vaga["detalhes"].get("impedimentos", []),
        "validacao":{"paginas":1,"formato":"A4","texto_pesquisavel":True,"sem_referencias_internas":True,
                     "sem_anexos_incorporados":True,"layout_oficial_preservado":True},
        "hash_pdf":sha256(pdf).hexdigest(), "revisao_humana_obrigatoria":True, "enviado":False}
    return conteudo, str(pagina), pdf


def preparar_entrevista(vaga: dict, perfil: PerfilComprovado, estilo: str) -> dict:
    itens = _ordenar([e for lista in perfil.atribuicoes.values() for e in lista], vaga)
    principal, complemento = itens[0], itens[1]
    curto = primeira_pessoa(principal.texto)
    completo = curto + " " + primeira_pessoa(complemento.texto)
    requisitos = vaga["detalhes"].get("requisitos", [])
    aderentes = [r["requisito"] for r in requisitos if r["atendido"]]
    pontos = ", ".join(aderentes[:3]) or vaga["detalhes"]["familia"]
    rh = [
        ("Apresente sua trajetória", 'Sou '+perfil.resumo(vaga["detalhes"]["familia"])[0].lower()+perfil.resumo(vaga["detalhes"]["familia"])[1:], [principal, complemento], "trajetória experiência apresentação"),
        ("Por que esta oportunidade?", f"O escopo de {vaga['titulo']} se relaciona com {pontos}. {curto} Quero entender as prioridades da equipe e onde posso contribuir com essa experiência.", [principal], "motivação empresa contribuição"),
        ("Como você contribui para a equipe?", completo, [principal, complemento], "contribuição relacionamento colaboração suporte"),
        ("Como falar sobre remuneração e logística?", "Quero avaliar responsabilidades, regime, benefícios e logística antes de confirmar condições. Ainda preciso validar os pontos pendentes desta oportunidade. Não há pretensão universal aprovada para preencher automaticamente.", [], "salário remuneração mudança disponibilidade"),
        ("Onde encontrou a vaga?", f"A oportunidade foi consultada em {vaga['fonte']}. O endereço e a data da consulta estão nas evidências desta preparação. Não foi enviada candidatura nem realizado contato pela Luna.", [], "origem candidatura canal"),
    ]
    tecnica = [
        ("Que experiência se aproxima do escopo?", completo, [principal, complemento], "experiência escopo técnica gestor"),
        ("Explique um trabalho profissional documentado", primeira_pessoa(principal.texto) + " Este é o escopo documentado. Para detalhar um incidente específico, preciso confirmar a situação, as decisões e o resultado; não vou inventar métricas.", [principal], "caso real ERP integração diagnóstico resultado"),
        ("Como explicaria sua atuação em sustentação?", primeira_pessoa(next((e.texto for e in itens if 'suporte' in normalizar(e.texto)), principal.texto)), [e for e in itens if 'suporte' in normalizar(e.texto)][:1], "sustentação usuários incidentes comunicação"),
    ]
    for requisito in requisitos:
        if not requisito["atendido"]:
            tecnica.append((f"E se perguntarem sobre {requisito['requisito']}?",
                f"Minha experiência comprovada é em {pontos}. A atuação específica com {requisito['requisito']} não está comprovada nas fontes consultadas; preciso esclarecer esse ponto e não convertê-lo em experiência profissional.",
                [principal], "lacuna " + requisito["requisito"]))
    def perguntas(lista):
        return [{"pergunta":p,"resposta":(r.split('. ',1)[0].rstrip('.')+'.' if estilo=='objetivo' else r),"compacto":r if len(r)<260 else r[:r.rfind(" ",0,257)]+'…',
                 "evidencias":_fontes_resposta(perfil,e),"palavras_chave":chaves,
                 "orientacao":"Rascunho para treino e revisão; não decorar nem completar lacunas com suposições.",
                 **({'roteiro':['Contextualizar o escopo documentado.','Explicar sua atuação com os fatos citados.','Confirmar detalhes do caso antes de informar resultados.']} if estilo=='detalhado' else {})}
                for p,r,e,chaves in lista]
    return {"titulo":"Preparação de entrevista", "empresa":vaga["empresa"],"vaga":vaga["titulo"],
        "estilo":estilo,"rh":perguntas(rh),"tecnica":perguntas(tecnica),
        "casos_documentados":[e.publico() for e in itens[:3]],
        "perguntas_ao_recrutador":["Quais problemas e prioridades essa pessoa deverá atender nos primeiros meses?",
            "Como a equipe organiza suporte, sustentação e escalonamento?",
            "Quais são as próximas etapas e o foco da conversa técnica?",
            "Qual é a modalidade, a frequência presencial e a estrutura da equipe?"],
        "incertezas":vaga["detalhes"].get("incertezas",[]),
        "revisao_humana_obrigatoria":True,"enviado":False}


def preparar_formulario(vaga: dict, perfil: PerfilComprovado, perguntas: list[str]) -> dict:
    padrao = ["Apresente sua experiência para esta vaga", "Formação acadêmica", "Experiência com SQL",
              "Anos profissionais com Python", "Nível de inglês", "Pretensão salarial"]
    respostas = []
    for pergunta in (perguntas or padrao)[:15]:
        pergunta = str(pergunta).strip()[:1000]
        chave = normalizar(pergunta)
        resposta, provas, situacao = None, [], "a_confirmar"
        if "apresente" in chave or "resumo" in chave or "trajetoria" in chave:
            resposta = perfil.resumo(vaga["detalhes"]["familia"])
            provas = [e for e in perfil.evidencias if e.natureza=="profissional"][:2]
            situacao = "rascunho_fundamentado"
        elif "forma" in chave or "graduacao" in chave:
            provas = [e for e in perfil.evidencias if e.natureza=="formacao"]
            resposta = "\n".join(e.texto for e in provas)
            situacao = "rascunho_fundamentado"
            if "bacharel" in chave:
                resposta = None
                situacao = "divergencia_a_confirmar"
        elif "python" in chave:
            fonte = perfil.documentos[CAMINHO_COMPETENCIAS]["conteudo"]
            linha = next((l for l in fonte.splitlines() if l.startswith("- **Python:") and "0 anos" in l), None)
            if linha:
                resposta = "0 anos de experiência profissional, conforme registro específico."
                provas = [perfil._evidencia(linha[2:].replace("**",""),"limite",CAMINHO_COMPETENCIAS)]
                situacao = "rascunho_fundamentado"
        elif "ingles" in chave:
            fonte = perfil.documentos[CAMINHO_PROTOCOLO]["conteudo"]
            linha = next((l for l in fonte.splitlines() if l.startswith("| Inglês |") and "A1" in l), None)
            if linha:
                resposta = "A1, conforme declaração registrada; não equivale a nível intermediário ou fluência."
                provas = [perfil._evidencia(linha,"limite",CAMINHO_PROTOCOLO)]
                situacao = "rascunho_fundamentado"
        elif "salari" in chave or "remunera" in chave or "pretensao" in chave:
            resposta = None
            situacao = "valor_especifico_depende_de_revisao"
        else:
            termos = next((termos for nome,termos in TERMOS.items() if normalizar(nome) in chave), ())
            provas = perfil.corresponder(termos, profissional=True) if termos else []
            if provas:
                resposta = primeira_pessoa(provas[0].texto)
                if re.search(r'\bsql\b',chave):
                    especifica=next((e for e in provas if e.texto.startswith('SQL:') and 'intermediário' in e.texto and 'mais de 2 anos' in e.texto),None)
                    if especifica:
                        resposta='Tenho nível intermediário em SQL e mais de dois anos de experiência profissional, com autonomia para consultas e atualizações em massa.'
                        provas=[especifica]
                situacao = "rascunho_fundamentado"
        respostas.append({"pergunta":pergunta,"resposta":resposta,"situacao":situacao,
                          "evidencias":[e.publico() for e in provas],"revisao_humana_obrigatoria":True})
    return {"titulo":"Respostas de formulário para revisão","empresa":vaga["empresa"],"vaga":vaga["titulo"],
            "respostas":respostas,"aviso":"Perguntas sem fonte específica ficam pendentes; não preencher identidade sensível ou valores por inferência.",
            "revisao_humana_obrigatoria":True,"enviado":False}
