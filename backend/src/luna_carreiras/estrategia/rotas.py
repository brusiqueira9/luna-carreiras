"""Endpoint privado exclusivamente de leitura; herda a entrada Tailscale existente."""
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from .repositorio import consultar


async def atender(request, base):
    if request.method != 'GET':
        return JSONResponse({'erro': 'A estratégia oferece somente consultas.'}, status_code=405)
    try:
        if len(request.query_params) != len(set(request.query_params.keys())) or any(len(request.query_params.getlist(k)) > 1 for k in request.query_params):
            raise ValueError('Filtro repetido.')
        resultado = await consultar(base, dict(request.query_params))
        return JSONResponse(jsonable_encoder(resultado), headers={'Cache-Control': 'no-store'})
    except ValueError:
        return JSONResponse({'erro': 'Confira o período, os recortes e a página informados.'}, status_code=400)
