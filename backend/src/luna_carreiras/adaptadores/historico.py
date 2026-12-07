"""Leitura da tabela canônica de candidaturas, sem executar HTML ou inferir envios."""
import json
import re
from html.parser import HTMLParser
from uuid import NAMESPACE_URL,uuid5

CAMINHO_HISTORICO='Áreas/Carreira/Candidaturas/relatorio-completo-de-candidaturas.html'


class LeitorHistorico(HTMLParser):
    def __init__(self):
        super().__init__();self.linhas=[];self.celulas=[];self.celula=None;self.empresa='';self.pequeno=False;self.atributos={}

    def handle_starttag(self,tag,atributos):
        if tag=='tr': self.celulas=[];self.atributos=dict(atributos)
        if tag=='td': self.celula='';self.empresa=''
        if tag=='br' and self.celula is not None:self.celula+='\n'
        if tag=='small':self.pequeno=True

    def handle_endtag(self,tag):
        if tag=='small': self.pequeno=False
        if tag=='td' and self.celula is not None:
            self.celulas.append((self.celula.strip(),self.empresa.strip()));self.celula=None
        if tag=='tr' and len(self.celulas)==17:
            codigo=re.match(r'^([A-Z]{2,6}-\d+)\b',self.celulas[0][0])
            if codigo:
                self.linhas.append({'codigo':codigo[1],'titulo':self.celulas[2][0].split('\n')[0].strip(),
                    'empresa':self.celulas[2][1] or 'A confirmar','envio':self.celulas[8][0],
                    'evidencia':self.celulas[9][0],'processo':self.atributos.get('data-status-processo','a_confirmar'),
                    'data':self.atributos.get('data-data',''),'comentario':self.atributos.get('data-comentario','')})

    def handle_data(self,texto):
        if self.celula is not None:
            self.celula+=texto
            if self.pequeno:self.empresa+=texto


async def consolidar_historico(conexao,origem,item):
    if item.caminho!=CAMINHO_HISTORICO:return
    leitor=LeitorHistorico();leitor.feed(item.conteudo)
    if not leitor.linhas: raise ValueError('Contrato do histórico canônico não reconhecido.')
    unicas={}
    conflitos=set()
    for linha in leitor.linhas:
        codigo=linha['codigo']
        if codigo in unicas and unicas[codigo]!=linha: conflitos.add(codigo)
        unicas[codigo]=linha
    for codigo in conflitos:
        await conexao.execute("INSERT INTO pendencias(id,tipo,descricao,situacao,origem,criado_em) VALUES($1,'conflito_historico',$2,'aberta',$3,now()) ON CONFLICT(id) DO NOTHING",uuid5(NAMESPACE_URL,'luna-conflito:'+codigo),'Mesmo ID com informações divergentes no relatório: '+codigo,str(origem))
    for linha in unicas.values():
        if linha['codigo'] in conflitos:continue
        def identificador(tipo):return uuid5(NAMESPACE_URL,'luna-historico:'+tipo+':'+linha['codigo'])
        empresa,vaga,candidatura,processo=(identificador(t) for t in ('empresa','vaga','candidatura','processo'))
        envio=linha['envio'].casefold()
        confirmado=('enviada' in envio or 'concluída' in envio or 'envio comprovado' in envio) and 'a confirmar' not in envio
        situacao='confirmada' if confirmado else 'em_revisao'
        await conexao.execute('INSERT INTO empresas(id,nome,criado_em) VALUES($1,$2,now()) ON CONFLICT(id) DO UPDATE SET nome=EXCLUDED.nome',empresa,linha['empresa'])
        await conexao.execute("INSERT INTO vagas(id,empresa_id,titulo,origem,situacao,criado_em,atualizado_em) VALUES($1,$2,$3,'cerebro','historica',now(),now()) ON CONFLICT(id) DO UPDATE SET titulo=EXCLUDED.titulo,atualizado_em=now()",vaga,empresa,linha['titulo'])
        await conexao.execute('INSERT INTO candidaturas(id,vaga_id,situacao,evidencias,criado_em,atualizado_em) VALUES($1,$2,$3,$4,now(),now()) ON CONFLICT(id) DO UPDATE SET situacao=EXCLUDED.situacao,evidencias=EXCLUDED.evidencias,atualizado_em=now()',candidatura,vaga,situacao,json.dumps(linha,ensure_ascii=False))
        await conexao.execute('INSERT INTO processos_seletivos(id,candidatura_id,situacao,etapa,criado_em,atualizado_em) VALUES($1,$2,$3,$4,now(),now()) ON CONFLICT(id) DO UPDATE SET situacao=EXCLUDED.situacao,etapa=EXCLUDED.etapa,atualizado_em=now()',processo,candidatura,linha['processo'],linha['comentario'] or None)
        await conexao.execute("INSERT INTO vinculos_registros(id,registro_origem_id,tipo_entidade,entidade_id,confianca,criado_em) VALUES($1,$2,'candidatura',$3,'fonte_canonica',now()) ON CONFLICT(id) DO UPDATE SET registro_origem_id=EXCLUDED.registro_origem_id",identificador('vinculo'),origem,candidatura)
