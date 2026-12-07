"""Reaproveita material existente e fontes factuais para a entrevista vinculada."""
from .repositorio import RepositorioAcompanhamento
from .regras import objeto

async def consultar(base,cid):
    acompanhamento=await RepositorioAcompanhamento(base).consultar(cid)
    async with base.pool.acquire() as c:
        existente=await c.fetchrow("""SELECT p.conteudo,p.fontes,p.criado_em FROM preparacoes p
            JOIN candidaturas ca ON ca.vaga_id=p.oportunidade_id WHERE ca.id=$1::uuid
            AND p.tipo='entrevista' ORDER BY p.criado_em DESC LIMIT 1""",cid)
    if existente:
        conteudo=objeto(existente['conteudo'])
        return {'natureza':'Preparação existente da oportunidade','titulo':acompanhamento['candidatura']['vaga'],
            'perguntas':[p for grupo in ('rh','tecnica') for p in conteudo.get(grupo,[])],
            'casos':conteudo.get('casos_documentados',[]),'agenda':acompanhamento['agenda']}
    from luna_carreiras.inteligencia.repositorio import RepositorioInteligencia
    perfil=await RepositorioInteligencia(base).perfil()
    casos=[e.publico() for lista in perfil.atribuicoes.values() for e in lista][:6]
    return {'natureza':'Roteiro apoiado no histórico confirmado; aderência específica exige anúncio completo',
        'titulo':acompanhamento['candidatura']['vaga'],'agenda':acompanhamento['agenda'],
        'casos':casos,'perguntas':[
            {'pergunta':'Como apresentar sua trajetória para esta vaga?','resposta':'Selecione abaixo experiências confirmadas que se relacionem aos requisitos do anúncio. Preserve cargos, datas e o alcance real da sua atuação.'},
            {'pergunta':'Que experiência concreta ajuda a explicar sua contribuição?','resposta':'Organize contexto, sua atuação e resultado efetivamente comprovado. Registre as dúvidas em vez de completar lacunas.'},
            {'pergunta':'O que esclarecer com o recrutador?','resposta':'Confirme responsabilidades, prioridades, equipe, modalidade e próximas etapas. Considere o retorno já registrado nesta candidatura.'}]}
