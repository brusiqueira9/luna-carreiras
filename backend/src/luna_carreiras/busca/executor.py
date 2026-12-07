"""Consulta fontes sequencialmente; falha parcial nunca apaga a última evidência."""
import asyncio
from datetime import datetime,timezone,timedelta
from uuid import UUID
from .catalogo import selecionar,IDS_ATIVOS
from .criterios import selecionar_vaga
from luna_carreiras.inteligencia.pontuacao import avaliar
from .datas import recencia
from .fontes_publicas import coletar
from .repositorio import RepositorioBusca,objeto,codificar

async def executar(r,tarefa,dados):
    busca=RepositorioBusca(r.base);agora=datetime.now(timezone.utc)
    ids_configurados=[f for f in dados['configuracao']['fontes'] if f in IDS_ATIVOS]
    fontes=selecionar(ids_configurados);resultados=[];novas=0;ids=[]
    perfil=await r.perfil()
    async with r.pool.acquire() as c:await c.execute("UPDATE execucoes_busca SET situacao='executando',iniciada_em=coalesce(iniciada_em,now()) WHERE tarefa_id=$1",UUID(str(tarefa['id'])))
    for fonte in fontes:
        anterior=await busca.anterior(fonte['id'])
        if anterior and agora-anterior['tentativa_em']<timedelta(hours=fonte['intervalo_horas']):
            falhou=(objeto(anterior['resultado']) or {}).get('situacao')=='indisponivel'
            resultados.append({'fonte':fonte['nome'],'id':fonte['id'],'situacao':'aguardando_intervalo' if falhou else 'reutilizada',
                'conferida_em':anterior['tentativa_em'].isoformat(),'ultima_valida_em':anterior['ultima_valida_em'].isoformat() if anterior['ultima_valida_em'] else None,
                'proxima_consulta_em':(anterior['tentativa_em']+timedelta(hours=fonte['intervalo_horas'])).isoformat(),
                'resultado_anterior':objeto(anterior['ultimo_resultado_valido'])})
            continue
        try:
            vagas,estado=await asyncio.to_thread(coletar,fonte)
            fora=0;recentes=0
            for vaga in vagas:
                d=recencia(vaga,agora)
                vaga['metadados'].update(fonte_busca_id=fonte['id'],publicacao_original=d['original'],precisao_publicacao=d['precisao'],publicacao_dia=d['dia'])
                if not selecionar_vaga({**vaga,'detalhes':avaliar(vaga,perfil)},agora)['elegivel']:
                    fora+=1
                    continue
                oid,nova=await r.salvar_oportunidade(vaga,perfil);novas+=int(nova);ids.append(oid)
                if d['em_7_dias']:recentes+=1
                else:fora+=1
            estado.update(id=fonte['id'],recentes=recentes,fora_da_selecao=fora,consultada_em=agora.isoformat())
            await busca.registrar_fonte(fonte['id'],estado,True)
            resultados.append(estado)
        except Exception as erro:
            estado={'id':fonte['id'],'fonte':fonte['nome'],'situacao':'indisponivel','classe':type(erro).__name__,
                'completa':False,'ultima_valida_em':anterior['ultima_valida_em'].isoformat() if anterior and anterior['ultima_valida_em'] else None,
                'orientacao':'Consulta não concluída; conferir a existência e data da última leitura válida.'}
            await busca.registrar_fonte(fonte['id'],estado,False);resultados.append(estado)
    def completa(x):
        if x['situacao']=='reutilizada':return (x.get('resultado_anterior') or {}).get('completa') is True
        return x.get('completa') is True
    tem_leitura=any(x.get('ultima_valida_em') or x['situacao'] not in ('indisponivel','aguardando_intervalo') for x in resultados)
    resultado={'situacao':'concluida' if all(completa(x) for x in resultados) else 'cobertura_parcial' if tem_leitura else 'indisponivel',
        'oportunidades':len(set(ids)),'novas':novas,'fontes':resultados,'envios_externos':0,'concluida_em':datetime.now(timezone.utc).isoformat()}
    await busca.terminar(tarefa['id'],resultado)
    return resultado
