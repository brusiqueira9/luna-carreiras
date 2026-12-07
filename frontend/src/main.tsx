import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Aplicacao } from "./Aplicacao";
import "./estilos.css";
import "./componentes.css";
import "./paginas.css";
import "./inteligencia/estilos.css";
import "./fluxo/estilos.css";
import "./rotina.css";
import "./tema-lima.css";

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <Aplicacao />
  </StrictMode>,
);
