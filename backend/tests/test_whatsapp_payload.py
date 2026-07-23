"""Parse do payload da Cloud API e verificação da assinatura — funções puras."""

import hashlib
import hmac

from app.services.whatsapp_payload import (
    assinatura_valida,
    extrair_eventos,
)


def _payload_texto(texto="gastei 50 no mercado", telefone="5511998887789",
                   mid="wamid.AAA"):
    return {
        "object": "whatsapp_business_account",
        "entry": [{
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": telefone, "id": mid, "timestamp": "1690000000",
                        "type": "text", "text": {"body": texto},
                    }],
                },
            }],
        }],
    }


def test_extrai_mensagem_de_texto():
    eventos = extrair_eventos(_payload_texto())
    assert len(eventos) == 1
    ev = eventos[0]
    assert ev.telefone == "5511998887789"
    assert ev.message_id == "wamid.AAA"
    assert ev.tipo == "text"
    assert ev.texto == "gastei 50 no mercado"


def test_status_de_entrega_e_ignorado():
    payload = {"entry": [{"changes": [{"value": {
        "statuses": [{"id": "wamid.X", "status": "delivered"}]
    }}]}]}
    assert extrair_eventos(payload) == []


def test_mensagem_nao_texto_vem_sem_texto():
    payload = _payload_texto()
    msg = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    del msg["text"]
    msg["type"] = "audio"
    msg["audio"] = {"id": "media-123"}
    eventos = extrair_eventos(payload)
    assert len(eventos) == 1
    assert eventos[0].tipo == "audio"
    assert eventos[0].texto is None


def test_payload_malformado_nao_levanta():
    assert extrair_eventos({}) == []
    assert extrair_eventos({"entry": [{}]}) == []
    assert extrair_eventos({"entry": [{"changes": [{"value": {}}]}]}) == []


def test_multiplas_mensagens_na_mesma_entry():
    payload = _payload_texto()
    value = payload["entry"][0]["changes"][0]["value"]
    value["messages"].append({
        "from": "5511900000000", "id": "wamid.BBB", "type": "text",
        "text": {"body": "recebi 20"},
    })
    eventos = extrair_eventos(payload)
    assert [e.message_id for e in eventos] == ["wamid.AAA", "wamid.BBB"]


def test_assinatura_valida_confere():
    raw = b'{"ok": true}'
    secret = "s3cr3t"
    assinatura = "sha256=" + hmac.new(
        secret.encode(), raw, hashlib.sha256
    ).hexdigest()
    assert assinatura_valida(raw, assinatura, secret) is True


def test_assinatura_invalida_recusa():
    assert assinatura_valida(b"corpo", "sha256=deadbeef", "s3cr3t") is False


def test_payload_nao_dict_nao_levanta():
    # JSON válido que não é objeto: o parser deve devolver vazio, nunca levantar.
    assert extrair_eventos([]) == []
    assert extrair_eventos("texto") == []
    assert extrair_eventos(123) == []


def test_assinatura_com_header_nao_ascii_recusa():
    # Headers HTTP são decodificados em latin-1; um byte >127 vira str não-ASCII,
    # que faz compare_digest levantar TypeError. Deve recusar, não explodir.
    assert assinatura_valida(b"corpo", "sha256=café", "s3cr3t") is False


def test_assinatura_ausente_ou_sem_secret_recusa():
    raw = b"corpo"
    boa = "sha256=" + hmac.new(b"s3cr3t", raw, hashlib.sha256).hexdigest()
    assert assinatura_valida(raw, None, "s3cr3t") is False
    assert assinatura_valida(raw, boa, "") is False
