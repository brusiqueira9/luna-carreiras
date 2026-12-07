"""Fontes iniciais publicas. Falha ou ausência de anúncio não vira vaga inventada."""

FONTES = (
    {"nome":"Grupo Minas Verde — Sul de Minas", "url":"https://minasverde.gupy.io/", "empresa":"Grupo Minas Verde", "oficial":True},
    {"nome":"Expresso Nepomuceno — Lavras", "url":"https://en.gupy.io/", "empresa":"Expresso Nepomuceno", "oficial":True},
    {"nome":"Citizen Experience — TI Varginha", "url":"https://cixcitizenexperience.gupy.io/jobs/12533201", "empresa":"Citizen Experience", "oficial":True},
    {"nome":"Stefanini — suporte e infraestrutura", "url":"https://stefanini.gupy.io/", "empresa":"Stefanini Group", "oficial":True},
    {"nome":"Betha — canal institucional", "url":"https://betha.inhire.app/vagas", "empresa":"Betha Sistemas", "oficial":True},
)

for fonte in FONTES:
    fonte["permissao"]="Página pública de carreiras; GET limitado, robots obrigatório, sem login, candidatura ou API privada."
