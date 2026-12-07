import {prefixoAplicacao} from './cliente';

export function Terminal(){
 return <iframe title="Terminal PowerShell do computador" src={prefixoAplicacao()+'/terminal/'} style={{width:'100%',height:'calc(100dvh - 175px)',border:'1px solid var(--linha)',borderRadius:7}}/>;
}
