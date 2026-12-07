"""Snapshot coerente de todos os registros. Sem paginação do painel ou escrita."""
from datetime import datetime, timezone
from .calculos import preparar_registros, analisar


async def consultar(base, filtros):
    async with base.pool.acquire() as b, b.transaction(isolation='repeatable_read', readonly=True):
        candidaturas = await b.fetch('''SELECT c.id::text,c.situacao,c.evidencias,v.titulo AS vaga,e.nome AS empresa,
            o.metadados,o.cidade,o.modalidade FROM candidaturas c
            LEFT JOIN vagas v ON v.id=c.vaga_id LEFT JOIN empresas e ON e.id=v.empresa_id
            LEFT JOIN oportunidades o ON o.id=c.vaga_id ORDER BY c.id''')
        processos = await b.fetch('SELECT candidatura_id::text,situacao,etapa FROM processos_seletivos WHERE candidatura_id IS NOT NULL')
        documentos = await b.fetch('''SELECT r.id::text AS origem_id,r.versao_origem AS versao,r.hash_conteudo AS hash,d.conteudo
            ,r.caminho_origem AS caminho FROM documentos_cerebro d JOIN registros_origem r ON r.id=d.registro_origem_id
            WHERE r.caminho_origem LIKE '%/relatorio-completo-de-candidaturas.html'
               OR r.caminho_origem = 'Administração/Registros/DEC-019 - prioridade a contratação verificável e canais diretos.md' ''')
        vinculos = await b.fetch("SELECT entidade_id::text AS candidatura_id,registro_origem_id::text AS origem_id FROM vinculos_registros WHERE tipo_entidade='candidatura' AND confianca='fonte_canonica'")
        propostas = await b.fetch('SELECT id::text,modo,situacao,canal,recibo,concluida_em,resumo_sha256 FROM propostas_candidatura')
        ensaios = await b.fetchval('SELECT count(*) FROM testes_envio_zoho')
        from luna_carreiras.acompanhamento.repositorio import eventos_conexao
        eventos = await eventos_conexao(b)
    registros = preparar_registros(candidaturas, processos, documentos, vinculos, propostas)
    from luna_carreiras.acompanhamento.regras import projetar
    por_candidatura = {}
    for evento in eventos:
        por_candidatura.setdefault(str(evento['candidatura_id']), []).append(evento)
    registros = [projetar(r, por_candidatura.get(r['id'], [])) for r in registros]
    resultado = analisar(registros, filtros, ensaios)
    resultado['consultado_em'] = datetime.now(timezone.utc).isoformat()
    return resultado
