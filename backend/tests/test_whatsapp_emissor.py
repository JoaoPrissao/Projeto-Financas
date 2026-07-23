"""Emissor de saída: monta a request da Graph API; o fake registra os envios."""

from unittest.mock import AsyncMock, patch

from app.services.whatsapp_emissor import EmissorFake, EmissorGraphApi


async def test_fake_registra_envio():
    emissor = EmissorFake()
    await emissor.enviar("5511998887789", "Registrado ✓")
    assert emissor.enviados == [("5511998887789", "Registrado ✓")]


async def test_graph_api_monta_a_request():
    emissor = EmissorGraphApi(
        token="TKN", phone_number_id="PNID", api_version="v22.0"
    )
    resp = AsyncMock()
    resp.raise_for_status = lambda: None
    client = AsyncMock()
    client.post.return_value = resp
    ctx = AsyncMock()
    ctx.__aenter__.return_value = client

    with patch(
        "app.services.whatsapp_emissor.httpx.AsyncClient", return_value=ctx
    ):
        await emissor.enviar("5511998887789", "oi")

    url = client.post.call_args.args[0]
    body = client.post.call_args.kwargs["json"]
    headers = client.post.call_args.kwargs["headers"]
    assert url == "https://graph.facebook.com/v22.0/PNID/messages"
    assert headers["Authorization"] == "Bearer TKN"
    assert body == {
        "messaging_product": "whatsapp",
        "to": "5511998887789",
        "type": "text",
        "text": {"body": "oi"},
    }
