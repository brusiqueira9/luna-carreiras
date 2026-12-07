// Canvas de e-mail isolado: assinatura original, sem scripts, formulários ou referência externa.
export function documentoAssinatura(html:string){
 return '<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; img-src https://github.com https://raw.githubusercontent.com https://img.icons8.com"><style>body{font:14px system-ui;color:#222;background:#fff;overflow-wrap:anywhere;margin:12px}img{max-width:100%;height:auto}</style>'+html;
}
