"""Validação da assinatura existente; não recria texto, links ou imagens."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

HOSTS_IMAGENS={'github.com','raw.githubusercontent.com','img.icons8.com'}

def utilizavel(conteudo):
    if not isinstance(conteudo,str) or not conteudo.strip() or len(conteudo)>100000:return False
    class Conferencia(HTMLParser):
        valida=True
        def handle_starttag(self,tag,atributos):
            if tag in {'script','iframe','object','embed','form','input'}:self.valida=False
            if any(nome.lower().startswith('on') for nome,_ in atributos):self.valida=False
            if tag=='img':
                url=urlsplit(dict(atributos).get('src',''))
                if url.scheme!='https' or url.hostname not in HOSTS_IMAGENS or url.username or url.password or url.port not in (None,443):self.valida=False
    p=Conferencia()
    try:p.feed(conteudo)
    except (ValueError,TypeError):return False
    return p.valida
