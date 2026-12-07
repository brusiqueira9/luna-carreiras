# Luna Carreiras — Plataforma Operacional de Processos Seletivos

![React 19](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?style=flat-square&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/Backend-Python_FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL_12_Migrations-4169E1?style=flat-square&logo=postgresql&logoColor=white)

Aplicação **full stack** para organização ponta a ponta de candidaturas, entrevistas, comunicações supervisionadas, agenda e estratégia de carreira. Inspirada na clareza operacional de ferramentas como o Linear, combina um frontend rápido em **React 19 + Vite + TypeScript** com um backend estruturado em **Python** e **12 migrações SQL** com rastreabilidade e idempotência.

---

## Telas em Funcionamento (Dados Fictícios de Demonstração)

### Visão Geral & Prioridades do Dia
![Luna Carreiras Visão Geral](docs/screenshots/carreiras-visao-geral-desktop.png)

### Gestão de Candidaturas & Pipeline
![Luna Carreiras Candidaturas](docs/screenshots/carreiras-candidaturas-desktop.png)

### Experiência Mobile
<p align="center">
  <img src="docs/screenshots/carreiras-mobile.png" alt="Luna Carreiras Mobile" width="320" />
</p>

---

## Principais Módulos

- **Visão Geral & Prioridades (`VisaoGeral.tsx`)**: consolida entrevistas iminentes, prazos de desafios técnicos, mensagens não lidas e pendências em uma única tela.
- **Pipeline de Candidaturas & Dossiê (`Candidaturas.tsx`, `DossieCandidatura.tsx`)**: acompanhamento por estágio (`triagem`, `desafio`, `entrevista`, `proposta`), aderência, histórico de interações e anexos de currículo em PDF.
- **Agenda & Processos Seletivos (`Agenda.tsx`, `Processos.tsx`)**: linha do tempo unificada de etapas e compromissos.
- **Comunicação Supervisionada (`Mensagens.tsx`, `backend/comunicacao/`)**: triagem, associação de e-mails a candidaturas e revisão explícita antes de qualquer envio.
- **Saúde Operacional & Auditoria (`Saude.tsx`, `migracoes/0003_operacao_e_auditoria.sql`)**: registro de eventos, proteção CSRF e nonces de idempotência.
- **Adaptadores Desacoplados**: camada de análise e entrevista configurada em **modo demonstração** por padrão (sem dependência de chaves externas de IA), pronta para receber webhooks plugáveis via `.env`.

---

## Arquitetura

```mermaid
flowchart LR
    FE["Frontend React 19 + Vite\n(Visão Geral, Pipeline, Agenda, Mensagens)"] <-->|"REST + CSRF"| API["Backend Python (FastAPI)\nDomínio · Aplicação · Adaptadores"]
    API <--> DB["PostgreSQL / SQLite\n(12 Migrações SQL)"]
    API -.->|"Opcional via .env"| MAIL["Provedor de E-mail\n(Supervisionado)"]
```

---

## Como Rodar Localmente

### Frontend
```bash
cd frontend
npm install
npm run typecheck
npm run build
```

### Backend
```bash
cd backend
cp ../.env.example .env
pip install -e .
```

> Todas as credenciais, integrações de e-mail e adaptadores opcionais são configurados exclusivamente via variáveis de ambiente (veja [`.env.example`](.env.example)).

---

## Ecossistema Luna

| Projeto | Descrição |
| :--- | :--- |
| [**luna-ha**](https://github.com/brusiqueira9/luna-ha) | Central de Comando 4.0 (TypeScript, React Three Fiber, ECharts) e Luna Home 2.0 para Home Assistant |
| [**luna-fusion**](https://github.com/brusiqueira9/luna-fusion) | Painel residencial tátil `ha-fusion` em React 19 + Three.js + Modo Vertical |
| [**luna-tablet**](https://github.com/brusiqueira9/luna-tablet) | PWA portrait mural para tablet de parede (compatível com Chrome 95+) |
| [**luna-carreiras**](https://github.com/brusiqueira9/luna-carreiras) | Plataforma full stack de gestão de candidaturas, agenda e processos seletivos *(este repositório)* |
| [**luna-automacoes**](https://github.com/brusiqueira9/luna-automacoes) | Automações Home Assistant, fluxos n8n e Controlador Audiovisual em Python |
| [**luna-design**](https://github.com/brusiqueira9/luna-design) | Design System 4.0, tokens, folhas de estilo e showcase interativo |
