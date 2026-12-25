"""
cabecalhos.py — Cabeçalhos de segurança nas respostas do backend (SEG-01, plano 06-04).

Middleware ASGI puro, não `BaseHTTPMiddleware`: o webhook da Meta lê o corpo em
fluxo, e o `BaseHTTPMiddleware` o consumiria antes. Só embrulha o `send`.

Só acrescenta o que a resposta ainda não tem (não sobrescreve o que a rota definiu).
Erros 500 não tratados saem do `ServerErrorMiddleware`, que fica por fora de tudo,
e ficam sem estes cabeçalhos: aceito.
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

CABECALHOS_BASICOS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
)
CACHE_API: tuple[bytes, bytes] = (b"cache-control", b"no-store")
CSP_API: tuple[bytes, bytes] = (
    b"content-security-policy",
    b"default-src 'none'; frame-ancestors 'none'",
)
HSTS: tuple[bytes, bytes] = (
    b"strict-transport-security",
    b"max-age=31536000; includeSubDomains",
)

# O Swagger/ReDoc carregam JS e CSS de CDN: uma CSP `default-src 'none'` os quebraria.
_PREFIXOS_DOCS = ("/docs", "/redoc")


def _caminho_de_docs(caminho: str) -> bool:
    return any(
        caminho == prefixo or caminho.startswith(prefixo + "/")
        for prefixo in _PREFIXOS_DOCS
    )


class CabecalhosSeguranca:
    def __init__(self, app: ASGIApp, hsts: bool = False):
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        caminho = scope.get("path", "")

        async def send_com_cabecalhos(mensagem: Message) -> None:
            if mensagem["type"] == "http.response.start":
                existentes = {nome.lower() for nome, _ in mensagem.get("headers", [])}
                extras = list(CABECALHOS_BASICOS)
                if caminho.startswith("/api/"):
                    extras.append(CACHE_API)
                if not _caminho_de_docs(caminho):
                    extras.append(CSP_API)
                if self.hsts:
                    extras.append(HSTS)
                mensagem = {
                    **mensagem,
                    "headers": [
                        *mensagem.get("headers", []),
                        *(par for par in extras if par[0] not in existentes),
                    ],
                }
            await send(mensagem)

        await self.app(scope, receive, send_com_cabecalhos)
