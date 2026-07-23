# Webhook WhatsApp (Meta Cloud API) — Fatia 2a — Plano de Implementação

> **Para quem executa:** implemente uma tarefa por vez, na ordem. Em cada passo (checkbox `- [ ]`): escreva o teste, rode e veja falhar, implemente o mínimo, rode e veja passar, commite. Não pule etapas nem agrupe tarefas.

**Goal:** Ligar o cérebro de conversa já existente ao canal real da Meta Cloud API — webhook de entrada (verificação de assinatura, deduplicação, `ack 200`, processamento em background) e saída via Graph API — testado localmente, sem depender de credenciais reais da Meta.

**Architecture:** O `POST /api/v1/whatsapp/webhook` é um handler fino: lê o corpo cru, valida o HMAC-SHA256 da Meta, parseia o payload em mensagens, faz o *claim* atômico de cada `message.id` (dedupe global via função `SECURITY DEFINER`), responde `200` e agenda um `BackgroundTask`. O task abre sua própria sessão, chama `processar_mensagem` (o cérebro intocado) e envia a resposta pela Graph API, atrás de uma interface `EmissorWhatsapp`. O extrator LLM passa a ser criado *lazy* (factory), de modo que o onboarding funcione sem `OPENAI_API_KEY`.

**Tech Stack:** FastAPI (async, `BackgroundTasks`, `Request` cru), SQLAlchemy 2.0 async + asyncpg, PostgreSQL 16 com RLS fail-closed, Alembic (DDL à mão via `op.execute`), `hmac`/`hashlib` (stdlib), `httpx` (outbound, import lazy), pytest + pytest-asyncio + httpx `ASGITransport`.

**Spec de origem:** `docs/design/2026-07-21-webhook-whatsapp-meta-2a-design.md`
**Branch:** `feat/whatsapp-webhook-meta` (a spec já está commitada aqui).

## Global Constraints

- **Testes rodam DENTRO do container:** `docker compose exec -T backend pytest -q` (o `.env` da raiz aponta `DATABASE_URL` para o serviço `db`, inacessível do host). Rodar um teste específico: `docker compose exec -T backend pytest -q tests/arquivo.py::teste`. Requer `docker compose up -d db backend` na raiz. O `conftest.py` cria e migra `financas_test_db` automaticamente na 1ª execução da sessão.
- **RLS é a fronteira de segurança.** Toda query de negócio roda sob o role `financas_app` com o GUC `app.current_tenant` setado via `SET LOCAL` (`aplicar_tenant` em `app/core/deps.py`). O tenant nunca é interpolado em SQL — sempre bind param. Padrão do tenant atual em SQL: `NULLIF(current_setting('app.current_tenant', true), '')::uuid`.
- **Acesso pré-tenant só por função `SECURITY DEFINER` blindada:** `LANGUAGE sql`, `SECURITY DEFINER`, `SET search_path = pg_catalog, public`, `REVOKE ALL ... FROM PUBLIC`, `GRANT EXECUTE ... TO financas_app`, corpo mínimo, **sem SQL dinâmico** (espelha `whatsapp_resolver_canal`).
- **Endpoints usam SQL cru via `text()`** (mesmo estilo de `app/api/v1/whatsapp.py`), não ORM. Os models existem só para o autogenerate do Alembic enxergar o schema (`target_metadata = Base.metadata`).
- **Segredos por ambiente, nunca versionados:** `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`. `WHATSAPP_API_VERSION` default `v22.0`. Todas opcionais no import (padrão do `OPENAI_API_KEY`).
- **Identidade Git (confirme antes do 1º commit):** `git config user.name "João Vitor Prissão Oliveira"` e `git config user.email "164431824+JoaoPrissao@users.noreply.github.com"`. Mensagens em Conventional Commits neutras (`feat:`, `test:`, `docs:`), sem qualquer assinatura de ferramenta.
- **Migration head atual:** `d4e1c2b3a5f6` (é o `down_revision` da nova migration).

---

### Task 1: Configuração — variáveis de ambiente da Meta

**Files:**
- Modify: `backend/app/core/config.py:63-66`
- Modify: `backend/tests/conftest.py:14-17`
- Test: `backend/tests/test_config_whatsapp.py`

**Interfaces:**
- Consumes: nada.
- Produces: `settings.WHATSAPP_APP_SECRET: str` (`""`), `settings.WHATSAPP_VERIFY_TOKEN: str` (`""`), `settings.WHATSAPP_TOKEN: str` (`""`), `settings.WHATSAPP_PHONE_NUMBER_ID: str` (`""`), `settings.WHATSAPP_API_VERSION: str` (`"v22.0"`).

- [ ] **Step 1: Escrever o teste dos novos defaults**

Acrescente ao final de `backend/tests/test_config_whatsapp.py`:

```python
def test_defaults_do_webhook_meta():
    assert settings.WHATSAPP_APP_SECRET == ""
    assert settings.WHATSAPP_VERIFY_TOKEN == ""
    assert settings.WHATSAPP_TOKEN == ""
    assert settings.WHATSAPP_PHONE_NUMBER_ID == ""
    assert settings.WHATSAPP_API_VERSION == "v22.0"
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_config_whatsapp.py::test_defaults_do_webhook_meta`
Expected: FAIL com `AttributeError: 'Settings' object has no attribute 'WHATSAPP_APP_SECRET'`.

- [ ] **Step 3: Adicionar as variáveis ao Settings**

Em `backend/app/core/config.py`, logo após o bloco do canal simulado (`WHATSAPP_SIMULACAO_SECRET`, ~linha 66), acrescente:

```python
        # ─── Canal real do WhatsApp (Meta Cloud API) ──
        self.WHATSAPP_APP_SECRET: str = os.getenv("WHATSAPP_APP_SECRET", "")
        self.WHATSAPP_VERIFY_TOKEN: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
        self.WHATSAPP_TOKEN: str = os.getenv("WHATSAPP_TOKEN", "")
        self.WHATSAPP_PHONE_NUMBER_ID: str = os.getenv(
            "WHATSAPP_PHONE_NUMBER_ID", ""
        )
        self.WHATSAPP_API_VERSION: str = os.getenv(
            "WHATSAPP_API_VERSION", "v22.0"
        )
```

- [ ] **Step 4: Defaults de teste no conftest**

Em `backend/tests/conftest.py`, no bloco de `os.environ.setdefault` do topo (após a linha do `WHATSAPP_SIMULACAO_SECRET`), acrescente os segredos de teste do webhook:

```python
os.environ.setdefault("WHATSAPP_APP_SECRET", "test-app-secret")
os.environ.setdefault("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
```

- [ ] **Step 5: Rodar o teste e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_config_whatsapp.py`
Expected: PASS (todos os testes do arquivo).

- [ ] **Step 6: Commit**

```bash
git add backend/app/core/config.py backend/tests/conftest.py backend/tests/test_config_whatsapp.py
git commit -m "feat: variaveis de ambiente do webhook whatsapp meta"
```

---

### Task 2: Deduplicação — tabela global + função SECURITY DEFINER

**Files:**
- Create: `backend/alembic/versions/2026_07_21_f7a3c9e1b2d5-dedupe_mensagens_whatsapp.py`
- Create: `backend/app/models/mensagem_whatsapp_processada.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/test_whatsapp_dedupe.py`

**Interfaces:**
- Consumes: nada.
- Produces: tabela `mensagens_whatsapp_processadas(message_id text PK, recebida_em timestamptz)`; função SQL `whatsapp_registrar_mensagem(p_message_id text) RETURNS boolean` — `true` se inseriu (id novo), `false` se já existia.

- [ ] **Step 1: Escrever o teste da função de claim**

Crie `backend/tests/test_whatsapp_dedupe.py`:

```python
"""A função de deduplicação faz o claim atômico do message_id."""

import pytest_asyncio
from sqlalchemy import text


async def _registrar(engine, message_id: str) -> bool:
    async with engine.begin() as c:
        return (
            await c.execute(
                text("SELECT whatsapp_registrar_mensagem(:m)"),
                {"m": message_id},
            )
        ).scalar()


async def test_primeiro_registro_retorna_true(app_engine):
    assert await _registrar(app_engine, "wamid.AAA") is True


async def test_registro_repetido_retorna_false(app_engine):
    assert await _registrar(app_engine, "wamid.BBB") is True
    assert await _registrar(app_engine, "wamid.BBB") is False
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_dedupe.py`
Expected: FAIL — `function whatsapp_registrar_mensagem(unknown) does not exist` (a migration ainda não existe).

- [ ] **Step 3: Escrever a migration**

Crie `backend/alembic/versions/2026_07_21_f7a3c9e1b2d5-dedupe_mensagens_whatsapp.py`:

```python
"""dedupe de mensagens do webhook whatsapp (tabela global + funcao claim)

Revision ID: f7a3c9e1b2d5
Revises: d4e1c2b3a5f6
Create Date: 2026-07-21 10:00:00.000000-03:00

Tabela global (sem RLS: nao tem tenant, guarda so ids opacos da Meta) e uma
funcao SECURITY DEFINER que faz o claim atomico de um message_id — o INSERT
... ON CONFLICT DO NOTHING serve de trava contra reentregas concorrentes.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f7a3c9e1b2d5"
down_revision: Union[str, None] = "d4e1c2b3a5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mensagens_whatsapp_processadas (
            message_id text PRIMARY KEY,
            recebida_em timestamptz NOT NULL DEFAULT now()
        );
        """
    )
    op.execute(
        "GRANT SELECT, INSERT ON mensagens_whatsapp_processadas TO financas_app;"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION whatsapp_registrar_mensagem(p_message_id text)
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
        DECLARE
            v_inserido boolean;
        BEGIN
            INSERT INTO public.mensagens_whatsapp_processadas (message_id)
            VALUES (p_message_id)
            ON CONFLICT (message_id) DO NOTHING;
            v_inserido := FOUND;   -- FOUND = true se o INSERT afetou 1 linha
            RETURN v_inserido;
        END;
        $fn$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION whatsapp_registrar_mensagem(text) FROM PUBLIC;"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION whatsapp_registrar_mensagem(text) "
        "TO financas_app;"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS whatsapp_registrar_mensagem(text);")
    op.execute("DROP TABLE IF EXISTS mensagens_whatsapp_processadas;")
```

> Por que `plpgsql` + `FOUND` e não `LANGUAGE sql`: um `INSERT ... ON CONFLICT DO NOTHING RETURNING true` que colide devolve **zero linhas** (viraria `NULL` em contexto escalar), e `INSERT ... RETURNING` não é subconsulta válida dentro de um `SELECT`. Em `plpgsql`, a variável de sistema `FOUND` fica `true` sse o `INSERT` afetou uma linha e `false` no conflito — exatamente a semântica de claim desejada, sempre `boolean` puro.

- [ ] **Step 4: Criar o model (para o autogenerate enxergar) e registrá-lo**

Crie `backend/app/models/mensagem_whatsapp_processada.py`:

```python
"""mensagem_whatsapp_processada.py — Idempotência do webhook.

Registro global (sem tenant, sem RLS) dos message_id já processados. Existe só
para o Alembic autogenerate enxergar a tabela; o acesso em runtime é pela função
SECURITY DEFINER `whatsapp_registrar_mensagem`.
"""

from datetime import datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MensagemWhatsappProcessada(Base):
    __tablename__ = "mensagens_whatsapp_processadas"

    message_id: Mapped[str] = mapped_column(Text, primary_key=True)
    recebida_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
```

Em `backend/app/models/__init__.py`, acrescente o import (junto aos demais de whatsapp) e o nome ao `__all__`:

```python
from app.models.mensagem_whatsapp_processada import MensagemWhatsappProcessada
```

```python
    "CanalWhatsapp", "CodigoPareamento", "ConversaBot",
    "MensagemWhatsappProcessada",
```

- [ ] **Step 5: Rodar o teste e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_dedupe.py`
Expected: PASS (o `conftest` aplica a nova migration no banco de teste ao subir a sessão; se a sessão de testes já estava rodando, ela recria o banco na primeira execução).

- [ ] **Step 6: Commit**

```bash
git add backend/alembic/versions/2026_07_21_f7a3c9e1b2d5-dedupe_mensagens_whatsapp.py backend/app/models/mensagem_whatsapp_processada.py backend/app/models/__init__.py backend/tests/test_whatsapp_dedupe.py
git commit -m "feat: dedupe de mensagens do webhook whatsapp (tabela + funcao claim)"
```

---

### Task 3: Desacoplar o extrator (factory lazy) — resolve o `FU-1b-b`

**Files:**
- Modify: `backend/app/services/whatsapp_extrator.py:157-164`
- Modify: `backend/app/services/whatsapp_service.py:54-134`
- Modify: `backend/app/api/v1/whatsapp.py:24,101-122`
- Modify: `backend/tests/test_whatsapp_api.py:12-21`
- Test: `backend/tests/test_whatsapp_api.py` (novo teste de onboarding sem key)

**Interfaces:**
- Consumes: `get_extrator() -> Extrator` (existente).
- Produces: `get_criar_extrator() -> Callable[[], Extrator]`; `processar_mensagem(db, criar_extrator: Callable[[], Extrator], telefone, texto) -> str` (assinatura alterada — o 2º parâmetro deixa de ser uma instância `Extrator` e passa a ser a factory).

- [ ] **Step 1: Escrever o teste do onboarding sem `OPENAI_API_KEY`**

Acrescente ao final de `backend/tests/test_whatsapp_api.py`:

```python
async def test_onboarding_funciona_sem_openai_key(
    client, usuario, admin_engine, monkeypatch
):
    """Consumir o código de pareamento não deve instanciar o extrator, então
    funciona mesmo sem OPENAI_API_KEY (regressão do acoplamento FU-1b-b)."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    r = await client.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(conta_id)},
        headers=usuario["headers"],
    )
    codigo = r.json()["codigo"]

    r = await client.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": "5511977770000", "texto": codigo},
        headers=_HDR_SIM,
    )
    assert r.status_code == 200, r.text
    assert "conectado" in r.json()["resposta"].lower()
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_api.py::test_onboarding_funciona_sem_openai_key`
Expected: FAIL com `503` (o `Depends(get_extrator)` do `/simulacao` levanta antes de processar, porque `OPENAI_API_KEY` está vazia).

- [ ] **Step 3: Adicionar a factory no extrator**

Em `backend/app/services/whatsapp_extrator.py`, ao final do arquivo (após `get_extrator`), acrescente:

```python
from typing import Callable  # adicionar ao import de typing no topo do arquivo


def get_criar_extrator() -> Callable[[], "Extrator"]:
    """Dependency FastAPI: devolve a *factory* (não instancia nada aqui).

    O serviço só chama a factory quando vai de fato extrair — assim o
    onboarding nunca exige a OPENAI_API_KEY. Os testes sobrescrevem esta
    dependency para injetar um fake.
    """
    return get_extrator
```

(O `Callable` já pode existir no import de `typing`; se não, junte-o a `Literal, Protocol`.)

- [ ] **Step 4: Fazer o serviço receber a factory**

Em `backend/app/services/whatsapp_service.py`:

Atualize o import do topo:

```python
from typing import Callable

from app.services.whatsapp_extrator import ContextoExtracao, Extrator
```

Mude a assinatura de `processar_mensagem` e a chamada de `_fluxo_mensagem`:

```python
async def processar_mensagem(
    db: AsyncSession,
    criar_extrator: Callable[[], Extrator],
    telefone: str,
    texto: str,
) -> str:
    telefone = normaliza_telefone(telefone)
    canal = (
        await db.execute(
            text(
                "SELECT tenant_id, conta_padrao_id, ativo "
                "FROM whatsapp_resolver_canal(:t)"
            ),
            {"t": telefone},
        )
    ).fetchone()

    if canal is None or not canal.ativo:
        return await _onboarding(db, telefone, texto)

    await aplicar_tenant(db, canal.tenant_id)
    return await _fluxo_mensagem(
        db, criar_extrator, telefone, canal.conta_padrao_id, texto
    )
```

Mude a assinatura de `_fluxo_mensagem` e instancie o extrator só na hora de extrair:

```python
async def _fluxo_mensagem(
    db: AsyncSession,
    criar_extrator: Callable[[], Extrator],
    telefone: str,
    conta_padrao_id,
    texto: str,
) -> str:
```

Dentro de `_fluxo_mensagem`, na linha que hoje é `resultado = await extrator.extrair(texto, contexto)`, passe a criar o extrator imediatamente antes:

```python
    contexto = await _montar_contexto(db, conta_padrao_id)
    extrator = criar_extrator()
    resultado = await extrator.extrair(texto, contexto)
```

(O ramo de confirmação `sim`/`não`, que roda **antes** dessa linha, não instancia o extrator — só o caminho de re-extração `outra` e o de nova mensagem chegam a `criar_extrator()`.)

- [ ] **Step 5: Atualizar o endpoint `/simulacao`**

Em `backend/app/api/v1/whatsapp.py`:

Troque o import da linha 24 (era `Extrator, get_extrator`; `Extrator` continua para o type hint da factory, `get_extrator` sai daqui):

```python
from app.services.whatsapp_extrator import Extrator, get_criar_extrator
from app.services.whatsapp_service import processar_mensagem
```

Adicione `Callable` ao topo do arquivo (o `whatsapp.py` ainda não importa `typing`):

```python
from typing import Callable
```

No handler `simulacao`, troque o parâmetro e a chamada:

```python
@router.post("/simulacao", response_model=SimulacaoResponse)
async def simulacao(
    payload: SimulacaoRequest,
    x_simulacao_secret: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    criar_extrator: Callable[[], Extrator] = Depends(get_criar_extrator),
):
    if settings.AMBIENTE == "prod":
        raise HTTPException(status_code=404, detail="Not Found")
    if (
        not settings.WHATSAPP_SIMULACAO_SECRET
        or x_simulacao_secret != settings.WHATSAPP_SIMULACAO_SECRET
    ):
        raise HTTPException(status_code=401, detail="Segredo inválido.")

    resposta = await processar_mensagem(
        db, criar_extrator, payload.telefone, payload.texto
    )
    return {"resposta": resposta}
```

- [ ] **Step 6: Atualizar o fixture `client_bot` para sobrescrever a factory**

Em `backend/tests/test_whatsapp_api.py`, no fixture `client_bot`, troque o override:

```python
@pytest_asyncio.fixture
async def client_bot(client):
    """client + Extrator fake injetado (sem rede)."""
    from app.main import app
    from app.services.whatsapp_extrator import ExtratorFake, get_criar_extrator

    app.dependency_overrides[get_criar_extrator] = lambda: (lambda: ExtratorFake())
    yield client
    # o fixture `client` limpa todos os overrides no teardown dele
```

- [ ] **Step 7: Rodar os testes do fluxo e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_api.py`
Expected: PASS (o novo teste sem key + todos os testes de fluxo já existentes, agora via a factory).

- [ ] **Step 8: Commit**

```bash
git add backend/app/services/whatsapp_extrator.py backend/app/services/whatsapp_service.py backend/app/api/v1/whatsapp.py backend/tests/test_whatsapp_api.py
git commit -m "feat: extrator lazy no fluxo do bot (onboarding sem openai key)"
```

---

### Task 4: Parse do payload + verificação de assinatura (funções puras)

**Files:**
- Create: `backend/app/services/whatsapp_payload.py`
- Test: `backend/tests/test_whatsapp_payload.py`

**Interfaces:**
- Consumes: nada.
- Produces: `MensagemInbound(telefone: str, message_id: str, tipo: str, texto: str | None)` (dataclass); `extrair_eventos(payload: dict) -> list[MensagemInbound]`; `assinatura_valida(raw: bytes, header: str | None, secret: str) -> bool`.

- [ ] **Step 1: Escrever os testes puros**

Crie `backend/tests/test_whatsapp_payload.py`:

```python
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


def test_assinatura_ausente_ou_sem_secret_recusa():
    raw = b"corpo"
    boa = "sha256=" + hmac.new(b"s3cr3t", raw, hashlib.sha256).hexdigest()
    assert assinatura_valida(raw, None, "s3cr3t") is False
    assert assinatura_valida(raw, boa, "") is False
```

- [ ] **Step 2: Rodar os testes e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_payload.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.whatsapp_payload'`.

- [ ] **Step 3: Implementar o módulo**

Crie `backend/app/services/whatsapp_payload.py`:

```python
"""whatsapp_payload.py — Parse do payload da Cloud API e verificação HMAC.

Funções puras (sem I/O), isoladas para teste direto. O parse tolera qualquer
forma de payload: no pior caso devolve lista vazia, nunca levanta.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass


@dataclass
class MensagemInbound:
    telefone: str
    message_id: str
    tipo: str
    texto: str | None


def extrair_eventos(payload: dict) -> list[MensagemInbound]:
    eventos: list[MensagemInbound] = []
    for entry in _lista(payload.get("entry")):
        for change in _lista(entry.get("changes")):
            value = change.get("value") or {}
            for msg in _lista(value.get("messages")):
                evento = _mensagem(msg)
                if evento is not None:
                    eventos.append(evento)
    return eventos


def _mensagem(msg: dict) -> MensagemInbound | None:
    telefone = msg.get("from")
    message_id = msg.get("id")
    tipo = msg.get("type")
    if not telefone or not message_id or not tipo:
        return None
    texto = None
    if tipo == "text":
        texto = (msg.get("text") or {}).get("body")
    return MensagemInbound(
        telefone=telefone, message_id=message_id, tipo=tipo, texto=texto
    )


def _lista(valor) -> list:
    return valor if isinstance(valor, list) else []


def assinatura_valida(raw: bytes, header: str | None, secret: str) -> bool:
    """Confere o X-Hub-Signature-256 (formato 'sha256=<hex>') contra o HMAC do
    corpo cru. Fail-closed: sem header ou sem secret configurado, recusa."""
    if not header or not secret:
        return False
    esperado = "sha256=" + hmac.new(
        secret.encode(), raw, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(esperado, header)
```

- [ ] **Step 4: Rodar os testes e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_payload.py`
Expected: PASS (8 testes).

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/whatsapp_payload.py backend/tests/test_whatsapp_payload.py
git commit -m "feat: parse do payload da cloud api e verificacao hmac do webhook"
```

---

### Task 5: Emissor de saída (Graph API + fake)

**Files:**
- Create: `backend/app/services/whatsapp_emissor.py`
- Test: `backend/tests/test_whatsapp_emissor.py`

**Interfaces:**
- Consumes: `settings.WHATSAPP_TOKEN`, `settings.WHATSAPP_PHONE_NUMBER_ID`, `settings.WHATSAPP_API_VERSION`.
- Produces: `EmissorWhatsapp` (Protocol, `async enviar(telefone: str, texto: str) -> None`); `EmissorGraphApi`; `EmissorFake` (com `enviados: list[tuple[str, str]]`); `get_emissor() -> EmissorWhatsapp`.

- [ ] **Step 1: Escrever os testes do emissor**

Crie `backend/tests/test_whatsapp_emissor.py`:

```python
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
```

- [ ] **Step 2: Rodar os testes e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_emissor.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.whatsapp_emissor'`.

- [ ] **Step 3: Implementar o emissor**

Crie `backend/app/services/whatsapp_emissor.py`:

```python
"""whatsapp_emissor.py — Envio de mensagens de saída (Graph API) + fake.

Interface provider-agnostic, no molde do Extrator. O adapter real usa httpx
com import lazy; o fake registra os envios em memória para os testes.
"""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmissorWhatsapp(Protocol):
    async def enviar(self, telefone: str, texto: str) -> None: ...


class EmissorFake:
    """Registra os envios em memória (testes)."""

    def __init__(self) -> None:
        self.enviados: list[tuple[str, str]] = []

    async def enviar(self, telefone: str, texto: str) -> None:
        self.enviados.append((telefone, texto))


class EmissorGraphApi:
    def __init__(
        self, token: str, phone_number_id: str, api_version: str
    ) -> None:
        self._token = token
        self._phone_number_id = phone_number_id
        self._api_version = api_version

    async def enviar(self, telefone: str, texto: str) -> None:
        url = (
            f"https://graph.facebook.com/{self._api_version}"
            f"/{self._phone_number_id}/messages"
        )
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {self._token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": telefone,
                    "type": "text",
                    "text": {"body": texto},
                },
            )
            resp.raise_for_status()


def get_emissor() -> EmissorWhatsapp:
    """Dependency FastAPI: o emissor real. Os testes sobrescrevem com o fake."""
    if not settings.WHATSAPP_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
        raise RuntimeError("Emissor WhatsApp não configurado.")
    return EmissorGraphApi(
        token=settings.WHATSAPP_TOKEN,
        phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
        api_version=settings.WHATSAPP_API_VERSION,
    )
```

> `import httpx` no topo é seguro: o `httpx` já é dependência do projeto (usado nos testes). O adapter só é **instanciado** quando há config, mas a importação do módulo não custa nada além do já presente.

- [ ] **Step 4: Rodar os testes e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_emissor.py`
Expected: PASS (2 testes).

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/whatsapp_emissor.py backend/tests/test_whatsapp_emissor.py
git commit -m "feat: emissor de saida do whatsapp (graph api + fake)"
```

---

### Task 6: Processador em background + provider da session factory

**Files:**
- Modify: `backend/app/core/database.py` (novo `get_session_factory`)
- Modify: `backend/app/services/whatsapp_service.py` (novo `processar_webhook` + constante)
- Test: `backend/tests/test_whatsapp_processador.py`

**Interfaces:**
- Consumes: `processar_mensagem(db, criar_extrator, telefone, texto)`; `async_session` (sessionmaker global); `EmissorWhatsapp`; `Callable[[], Extrator]`.
- Produces: `get_session_factory() -> async_sessionmaker[AsyncSession]`; `processar_webhook(session_factory, criar_extrator, emissor, telefone, tipo, texto) -> None`; constante `MSG_SO_TEXTO`.

- [ ] **Step 1: Escrever o teste do caminho não-texto**

Crie `backend/tests/test_whatsapp_processador.py`:

```python
"""O processador em background emite orientação para não-texto sem tocar o
cérebro; o caminho de texto é coberto na integração do webhook (Task 7)."""

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.whatsapp_emissor import EmissorFake
from app.services.whatsapp_extrator import ExtratorFake
from app.services.whatsapp_service import MSG_SO_TEXTO, processar_webhook


async def test_nao_texto_emite_orientacao(app_engine):
    session_factory = async_sessionmaker(app_engine, expire_on_commit=False)
    emissor = EmissorFake()

    await processar_webhook(
        session_factory,
        lambda: ExtratorFake(),
        emissor,
        telefone="5511998887789",
        tipo="audio",
        texto=None,
    )

    assert emissor.enviados == [("5511998887789", MSG_SO_TEXTO)]
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_processador.py`
Expected: FAIL — `ImportError: cannot import name 'MSG_SO_TEXTO'` (ou `processar_webhook`).

- [ ] **Step 3: Adicionar o provider da session factory**

Em `backend/app/core/database.py`, após a definição de `async_session` (~linha 47), acrescente:

```python
def get_session_factory():
    """Dependency FastAPI: a fábrica de sessões global. Um BackgroundTask abre
    a própria sessão com ela (a sessão do request já foi fechada). Os testes
    sobrescrevem para apontar ao banco de teste."""
    return async_session
```

- [ ] **Step 4: Implementar o processador em background**

Em `backend/app/services/whatsapp_service.py`, acrescente a constante junto às demais `_MSG_*` (exportada, sem underscore, para os testes e o handler a usarem):

```python
MSG_SO_TEXTO = "Por ora só entendo texto — ex.: 'gastei 50 no mercado'."
```

Acrescente os imports necessários ao topo do arquivo:

```python
import logging

from app.services.whatsapp_emissor import EmissorWhatsapp

logger = logging.getLogger(__name__)
```

E acrescente a função ao final do arquivo:

```python
async def processar_webhook(
    session_factory,
    criar_extrator: Callable[[], Extrator],
    emissor: EmissorWhatsapp,
    telefone: str,
    tipo: str,
    texto: str | None,
) -> None:
    """Roda fora do ciclo do request (BackgroundTask): abre a própria sessão,
    obtém a resposta do cérebro (ou a orientação de não-texto) e a envia."""
    try:
        if tipo != "text":
            resposta = MSG_SO_TEXTO
        else:
            async with session_factory() as db:
                try:
                    resposta = await processar_mensagem(
                        db, criar_extrator, telefone, texto or ""
                    )
                    await db.commit()
                except Exception:
                    await db.rollback()
                    raise
    except Exception:
        logger.exception("Falha ao processar mensagem do webhook.")
        return

    try:
        await emissor.enviar(telefone, resposta)
    except Exception:
        logger.exception("Falha ao enviar resposta pelo WhatsApp.")
```

- [ ] **Step 5: Rodar o teste e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_processador.py`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/core/database.py backend/app/services/whatsapp_service.py backend/tests/test_whatsapp_processador.py
git commit -m "feat: processador em background do webhook whatsapp"
```

---

### Task 7: Router do webhook (GET verificação + POST inbound) + registro

**Files:**
- Create: `backend/app/api/v1/whatsapp_webhook.py`
- Modify: `backend/app/main.py:27,113-115`
- Test: `backend/tests/test_whatsapp_webhook.py`

**Interfaces:**
- Consumes: `extrair_eventos`, `assinatura_valida` (Task 4); `get_emissor` (Task 5); `processar_webhook`, `get_session_factory` (Task 6); `get_criar_extrator` (Task 3); `whatsapp_registrar_mensagem` (Task 2); `settings.WHATSAPP_VERIFY_TOKEN`, `settings.WHATSAPP_APP_SECRET`.
- Produces: `router` com `GET /webhook` e `POST /webhook`, montado em `/api/v1/whatsapp`.

- [ ] **Step 1: Escrever os testes de integração do webhook**

Crie `backend/tests/test_whatsapp_webhook.py`:

```python
"""Webhook real: verificação GET, assinatura HMAC, dedupe, fluxo e não-texto.

O BackgroundTask roda dentro do ASGITransport (após a resposta), então os
efeitos (emissor fake, transação gravada) são observáveis após o POST.
"""

import hashlib
import hmac
import json
import uuid

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

_TEL = "5511990001122"
_SECRET = "test-app-secret"  # igual ao default do conftest


def _assinar(corpo: bytes) -> str:
    return "sha256=" + hmac.new(_SECRET.encode(), corpo, hashlib.sha256).hexdigest()


def _payload(texto, mid, telefone=_TEL, tipo="text"):
    msg = {"from": telefone, "id": mid, "type": tipo}
    if tipo == "text":
        msg["text"] = {"body": texto}
    return {"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}


async def _cria_conta(admin_engine, tenant_id) -> uuid.UUID:
    async with admin_engine.begin() as c:
        return (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'Carteira', 'corrente') RETURNING id"
                ),
                {"t": tenant_id},
            )
        ).scalar()


@pytest_asyncio.fixture
async def webhook_ctx(client, app_engine, usuario, admin_engine):
    """client + overrides do webhook (session factory de teste, emissor fake,
    extrator fake) + um telefone já pareado ao tenant do usuário."""
    from app.main import app
    from app.core.database import get_session_factory
    from app.services.whatsapp_emissor import EmissorFake, get_emissor
    from app.services.whatsapp_extrator import ExtratorFake, get_criar_extrator

    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO canais_whatsapp "
                "(tenant_id, telefone, conta_padrao_id, ativo) "
                "VALUES (:t, :tel, :conta, true)"
            ),
            {"t": usuario["tenant_id"], "tel": _TEL, "conta": conta_id},
        )

    emissor = EmissorFake()
    test_sessionmaker = async_sessionmaker(app_engine, expire_on_commit=False)
    app.dependency_overrides[get_session_factory] = lambda: test_sessionmaker
    app.dependency_overrides[get_emissor] = lambda: emissor
    app.dependency_overrides[get_criar_extrator] = lambda: (lambda: ExtratorFake())
    yield client, emissor, usuario


async def test_get_verificacao_devolve_challenge(client):
    r = await client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "12345",
        },
    )
    assert r.status_code == 200
    assert r.text == "12345"


async def test_get_verificacao_token_errado_403(client):
    r = await client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "errado",
            "hub.challenge": "12345",
        },
    )
    assert r.status_code == 403


async def test_post_assinatura_invalida_403(webhook_ctx):
    client, _, _ = webhook_ctx
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.1")).encode()
    r = await client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": "sha256=deadbeef",
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 403


async def test_post_texto_processa_e_responde(webhook_ctx, admin_engine):
    client, emissor, usuario = webhook_ctx
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.2")).encode()
    r = await client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": _assinar(corpo),
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 200
    # o fake registrou uma resposta de confirmação ao número
    assert len(emissor.enviados) == 1
    destino, resposta = emissor.enviados[0]
    assert destino == _TEL
    assert "confirma" in resposta.lower()


async def test_post_dedupe_ignora_reentrega(webhook_ctx):
    client, emissor, _ = webhook_ctx
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.3")).encode()
    headers = {"X-Hub-Signature-256": _assinar(corpo),
               "Content-Type": "application/json"}
    r1 = await client.post("/api/v1/whatsapp/webhook", content=corpo, headers=headers)
    r2 = await client.post("/api/v1/whatsapp/webhook", content=corpo, headers=headers)
    assert r1.status_code == 200 and r2.status_code == 200
    # mesmo message_id duas vezes -> processado só uma
    assert len(emissor.enviados) == 1


async def test_post_nao_texto_orienta(webhook_ctx):
    client, emissor, _ = webhook_ctx
    corpo = json.dumps(_payload(None, "wamid.4", tipo="audio")).encode()
    r = await client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": _assinar(corpo),
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 200
    assert len(emissor.enviados) == 1
    assert "só entendo texto" in emissor.enviados[0][1].lower()
```

- [ ] **Step 2: Rodar os testes e ver falhar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_webhook.py`
Expected: FAIL — 404 nas rotas do webhook (router ainda não existe/registrado).

- [ ] **Step 3: Implementar o router do webhook**

Crie `backend/app/api/v1/whatsapp_webhook.py`:

```python
"""whatsapp_webhook.py — Canal real da Meta Cloud API.

GET: verificação de subscrição (hub.challenge). POST: inbound — verifica a
assinatura HMAC, deduplica por message_id (claim atômico), responde 200 e
agenda o processamento em background. Nenhuma regra de negócio aqui: o
BackgroundTask chama o mesmo `processar_mensagem` do canal simulado.
"""

import json
from typing import Callable

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db, get_session_factory
from app.services.whatsapp_emissor import EmissorWhatsapp, get_emissor
from app.services.whatsapp_extrator import Extrator, get_criar_extrator
from app.services.whatsapp_payload import assinatura_valida, extrair_eventos
from app.services.whatsapp_service import processar_webhook

router = APIRouter()


@router.get("/webhook", response_class=PlainTextResponse)
async def verificar_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    """Verificação de subscrição da Meta: ecoa o challenge se o token bater."""
    if (
        hub_mode == "subscribe"
        and settings.WHATSAPP_VERIFY_TOKEN
        and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN
    ):
        return PlainTextResponse(hub_challenge or "")
    raise HTTPException(status_code=403, detail="Verificação inválida.")


@router.post("/webhook")
async def receber_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    session_factory=Depends(get_session_factory),
    emissor: EmissorWhatsapp = Depends(get_emissor),
    criar_extrator: Callable[[], Extrator] = Depends(get_criar_extrator),
):
    raw = await request.body()
    if not assinatura_valida(raw, x_hub_signature_256, settings.WHATSAPP_APP_SECRET):
        raise HTTPException(status_code=403, detail="Assinatura inválida.")

    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return Response(status_code=200)

    for ev in extrair_eventos(payload):
        novo = (
            await db.execute(
                text("SELECT whatsapp_registrar_mensagem(:m)"),
                {"m": ev.message_id},
            )
        ).scalar()
        if novo:
            background_tasks.add_task(
                processar_webhook,
                session_factory,
                criar_extrator,
                emissor,
                ev.telefone,
                ev.tipo,
                ev.texto,
            )
    await db.commit()  # torna o claim durável antes do ack e do background
    return Response(status_code=200)
```

- [ ] **Step 4: Registrar o router no main**

Em `backend/app/main.py`, adicione o import junto aos demais routers (~linha 27):

```python
from app.api.v1 import whatsapp_webhook as whatsapp_webhook_router
```

E registre-o no mesmo prefixo do whatsapp (logo após o `include_router` do `whatsapp_router`, ~linha 115):

```python
app.include_router(
    whatsapp_webhook_router.router, prefix="/api/v1/whatsapp", tags=["whatsapp"]
)
```

- [ ] **Step 5: Rodar os testes e ver passar**

Run: `docker compose exec -T backend pytest -q tests/test_whatsapp_webhook.py`
Expected: PASS (7 testes).

- [ ] **Step 6: Rodar a suíte inteira**

Run: `docker compose exec -T backend pytest -q`
Expected: PASS — todos os testes (a suíte anterior + os novos do webhook).

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/v1/whatsapp_webhook.py backend/app/main.py backend/tests/test_whatsapp_webhook.py
git commit -m "feat: webhook da meta cloud api ligado ao cerebro do bot"
```

---

## Smoke local (fecha o critério de "pronto")

Após as 7 tarefas, com `docker compose up -d db backend` e um `.env` de dev
contendo `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `OPENAI_API_KEY` (real,
para o extrator) e `WHATSAPP_TOKEN`/`WHATSAPP_PHONE_NUMBER_ID` (podem ser
placeholders — o outbound vai falhar no envio, mas o log confirma a resposta):

1. **Verificação GET** — deve ecoar o challenge:
   ```bash
   curl -s "http://localhost:8000/api/v1/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=<verify>&hub.challenge=42"
   # -> 42
   ```
2. **POST inbound** — assinar o corpo e postar (após parear um número via app):
   ```bash
   BODY='{"entry":[{"changes":[{"value":{"messages":[{"from":"55...","id":"wamid.smoke1","type":"text","text":{"body":"gastei 50 no mercado"}}]}}]}]}'
   SIG="sha256=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "<app_secret>" | awk '{print $2}')"
   curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/whatsapp/webhook \
     -H "X-Hub-Signature-256: $SIG" -H "Content-Type: application/json" -d "$BODY"
   # -> 200; nos logs do backend, a resposta de confirmação ao número
   ```
3. **Assinatura errada** — deve dar 403:
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/whatsapp/webhook \
     -H "X-Hub-Signature-256: sha256=deadbeef" -H "Content-Type: application/json" -d "$BODY"
   # -> 403
   ```

---

## Notas de escopo (o que NÃO fazer nesta fatia)

- Sem rate limiting, TTL/limpeza da tabela de dedupe, retry/at-least-once, tipos
  de mídia ricos ou observabilidade além dos `logger.exception` (Fatia 2b).
- Sem reconhecimento de conta/categoria por menção — a conta continua sendo a
  padrão do canal (Fatia 2c).
- Sem setup operacional da Meta nem preenchimento de `NEXT_PUBLIC_WHATSAPP_NUMERO`.
