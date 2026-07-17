# Registro de transações por WhatsApp — Fatia 1a (backend) — Plano de Implementação

> **Para quem executa:** implemente uma tarefa por vez, na ordem. Em cada passo (checkbox `- [ ]`): escreva o teste, rode e veja falhar, implemente o mínimo, rode e veja passar, commite. Não pule etapas nem agrupe tarefas.

**Goal:** Construir o backend do registro de transações por WhatsApp — extração por LLM, confirmação, onboarding por código de pareamento — exercitado por um canal simulado (endpoint interno), sem integração com a Meta.

**Architecture:** Uma mensagem `(telefone, texto)` chega ao endpoint simulado (sem JWT). O telefone é resolvido para um tenant por função `SECURITY DEFINER` pré-tenant (mesmo padrão do login); a partir daí o GUC `app.current_tenant` é aplicado (`SET LOCAL`) e todo o resto roda sob RLS. Um serviço de conversa (máquina de estado `sem_pendencia`/`aguardando_confirmacao`) chama o Extrator (interface provider-agnostic, adapter OpenAI GPT-mini) e, na confirmação, grava a transação. Onboarding: o app gera um código de 6 dígitos (autenticado); o telefone o envia pelo canal, uma função `SECURITY DEFINER` consome o código e cria o vínculo.

**Tech Stack:** FastAPI (async), SQLAlchemy 2.0 async + asyncpg, PostgreSQL 16 com RLS fail-closed, Alembic (migrations com DDL escrita à mão via `op.execute`), OpenAI Python SDK (`chat.completions.parse` + structured outputs), pytest + pytest-asyncio + httpx ASGITransport.

**Spec de origem:** `docs/design/2026-07-16-registro-transacoes-whatsapp-design.md`
**Branch:** `feat/whatsapp-ia-registro` (a spec já está commitada aqui).

## Global Constraints

- **RLS é a fronteira de segurança.** Toda query de negócio roda sob o role `financas_app` com o GUC `app.current_tenant` setado via `SET LOCAL` (`aplicar_tenant` em `app/core/deps.py`). O tenant nunca é interpolado em SQL — sempre bind param. Padrão do tenant atual em SQL: `NULLIF(current_setting('app.current_tenant', true), '')::uuid`.
- **Acesso pré-tenant só por função `SECURITY DEFINER` blindada:** `LANGUAGE sql`/`plpgsql`, `SECURITY DEFINER`, `SET search_path = pg_catalog, public`, `REVOKE ALL ... FROM PUBLIC`, `GRANT EXECUTE ... TO financas_app`, corpo mínimo, **sem SQL dinâmico** (espelha `auth_buscar_usuario_por_email`).
- **Endpoints usam SQL cru via `text()`** (mesmo estilo de `app/api/v1/transacoes.py`), não ORM. Os models existem só para o autogenerate do Alembic enxergar o schema (`target_metadata = Base.metadata`).
- **`sentido` é sempre derivado de `tipo`** (`despesa→saida`, `receita→entrada`); nunca vem do cliente/LLM. Respeita o CHECK `ck_transacoes_tipo_sentido`.
- **Segredos por ambiente, nunca versionados:** `OPENAI_API_KEY`, `WHATSAPP_SIMULACAO_SECRET`. `OPENAI_MODEL` default `gpt-4o-mini`.
- **Identidade Git (obrigatória antes do 1º commit):** `git config user.name "João Vitor Prissão Oliveira"` e `git config user.email "164431824+JoaoPrissao@users.noreply.github.com"`. Mensagens em Conventional Commits neutras (`feat:`, `test:`, `docs:`), sem qualquer assinatura de ferramenta.
- **Pré-requisito de teste:** Postgres de pé (`docker compose up -d db` na raiz) e `DATABASE_URL` / `DATABASE_URL_ADMIN` no `.env` do backend. O `conftest.py` cria e migra `financas_test_db` automaticamente. Comandos `pytest` rodam de `backend/`.
- **Migration head atual:** `ab9252316b34` (é o `down_revision` da nova migration).

---

### Task 1: Dependências e configuração

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `backend/app/core/config.py`
- Modify: `backend/tests/conftest.py:1-31` (env defaults no topo do módulo)
- Test: `backend/tests/test_config_whatsapp.py`

**Interfaces:**
- Consumes: nada.
- Produces: `settings.AMBIENTE: str` (default `"dev"`), `settings.OPENAI_API_KEY: str` (default `""`), `settings.OPENAI_MODEL: str` (default `"gpt-4o-mini"`), `settings.WHATSAPP_SIMULACAO_SECRET: str` (default `""`).

- [ ] **Step 1: Adicionar a dependência do OpenAI**

Em `backend/requirements.txt`, acrescente ao final da seção de integrações (após a linha do `httpx`):

```
# ─── LLM (extração de transações por linguagem natural) ──
openai==1.109.1
```

- [ ] **Step 2: Escrever o teste dos defaults de configuração**

Crie `backend/tests/test_config_whatsapp.py`:

```python
"""Configurações novas do fluxo de WhatsApp têm defaults seguros."""

from app.core.config import settings


def test_ambiente_default_dev():
    assert settings.AMBIENTE in ("dev", "test", "prod")


def test_openai_model_tem_default():
    assert settings.OPENAI_MODEL  # nunca vazio


def test_segredos_sao_strings():
    # Ausentes viram string vazia (opcionais), nunca None nem exceção.
    assert isinstance(settings.OPENAI_API_KEY, str)
    assert isinstance(settings.WHATSAPP_SIMULACAO_SECRET, str)
```

- [ ] **Step 3: Rodar o teste e ver falhar**

Run: `cd backend && pytest tests/test_config_whatsapp.py -v`
Expected: FAIL com `AttributeError: 'Settings' object has no attribute 'AMBIENTE'`.

- [ ] **Step 4: Adicionar os campos ao Settings**

Em `backend/app/core/config.py`, dentro de `__init__`, após o bloco `# ─── CORS ─` (antes do `@staticmethod`):

```python
        # ─── Ambiente ─────────────────────────────────
        # "dev" | "test" | "prod". Controla a exposição do canal simulado.
        self.AMBIENTE: str = os.getenv("AMBIENTE", "dev")

        # ─── LLM (extração de transações) ─────────────
        # Opcionais no import (dev/test rodam sem): a ausência só falha quando
        # o extrator real é efetivamente instanciado (get_extrator -> 503).
        self.OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
        self.OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        # ─── Canal simulado do WhatsApp (dev-only) ────
        self.WHATSAPP_SIMULACAO_SECRET: str = os.getenv(
            "WHATSAPP_SIMULACAO_SECRET", ""
        )
```

- [ ] **Step 5: Garantir o segredo do canal simulado nos testes**

No topo de `backend/tests/conftest.py`, logo após `import os` (linha 12) e antes dos demais imports, acrescente:

```python
# Defaults de ambiente para os testes de integração do canal simulado.
# Setados ANTES de qualquer import de app.core.config (settings é singleton).
os.environ.setdefault("AMBIENTE", "dev")
os.environ.setdefault("WHATSAPP_SIMULACAO_SECRET", "test-simulacao-secret")
```

- [ ] **Step 6: Rodar o teste e ver passar**

Run: `cd backend && pytest tests/test_config_whatsapp.py -v`
Expected: PASS (3 passed).

- [ ] **Step 7: Commit**

```bash
git add backend/requirements.txt backend/app/core/config.py backend/tests/conftest.py backend/tests/test_config_whatsapp.py
git commit -m "feat: configuracao para extrator LLM e canal simulado de whatsapp"
```

---

### Task 2: Migration — tabelas, RLS e funções SECURITY DEFINER

**Files:**
- Create: `backend/alembic/versions/2026_07_16_d4e1c2b3a5f6-canais_whatsapp_e_bot.py`
- Modify: `backend/tests/conftest.py:96-108` (loop de limpeza `_limpa_dados`)
- Test: `backend/tests/test_whatsapp_db.py`

**Interfaces:**
- Consumes: schema existente (`tenants`, `usuarios`, `contas`, role `financas_app`, seed de `categorias`).
- Produces (objetos de banco):
  - Tabelas `canais_whatsapp`, `codigos_pareamento`, `conversas_bot` (com RLS `tenant_isolation`).
  - `whatsapp_resolver_canal(p_telefone text) -> TABLE(tenant_id uuid, conta_padrao_id uuid, ativo boolean)`.
  - `whatsapp_consumir_codigo(p_codigo text, p_telefone text) -> TABLE(tenant_id uuid)`.

- [ ] **Step 1: Escrever o teste de banco (schema + funções)**

Crie `backend/tests/test_whatsapp_db.py`:

```python
"""Migration do WhatsApp: tabelas com RLS + funções SECURITY DEFINER."""

import uuid

from sqlalchemy import text


async def test_tabelas_existem(admin_engine):
    async with admin_engine.connect() as c:
        nomes = (
            await c.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema='public' AND table_name = ANY(:n)"
                ),
                {"n": ["canais_whatsapp", "codigos_pareamento", "conversas_bot"]},
            )
        ).scalars().all()
    assert set(nomes) == {"canais_whatsapp", "codigos_pareamento", "conversas_bot"}


async def test_rls_ativa_nas_tabelas(admin_engine):
    async with admin_engine.connect() as c:
        rows = (
            await c.execute(
                text(
                    "SELECT relname FROM pg_class "
                    "WHERE relrowsecurity AND relname = ANY(:n)"
                ),
                {"n": ["canais_whatsapp", "codigos_pareamento", "conversas_bot"]},
            )
        ).scalars().all()
    assert set(rows) == {"canais_whatsapp", "codigos_pareamento", "conversas_bot"}


async def test_telefone_unico_global(admin_engine):
    """Dois canais com o mesmo telefone violam a UNIQUE, mesmo em tenants distintos."""
    t1, t2 = uuid.uuid4(), uuid.uuid4()
    async with admin_engine.begin() as c:
        for t in (t1, t2):
            await c.execute(
                text("INSERT INTO tenants (id, nome) VALUES (:t, 'X')"), {"t": t}
            )
        conta1 = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": t1},
            )
        ).scalar()
        conta2 = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": t2},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO canais_whatsapp (tenant_id, telefone, conta_padrao_id) "
                "VALUES (:t, '5511999990000', :c)"
            ),
            {"t": t1, "c": conta1},
        )
    import pytest

    with pytest.raises(Exception):  # UniqueViolation encapsulada
        async with admin_engine.begin() as c:
            await c.execute(
                text(
                    "INSERT INTO canais_whatsapp (tenant_id, telefone, conta_padrao_id) "
                    "VALUES (:t, '5511999990000', :c)"
                ),
                {"t": t2, "c": conta2},
            )


async def test_consumir_codigo_vincula_e_e_single_use(admin_engine, app_engine):
    """A função (SECURITY DEFINER, chamável pelo role da app) consome um código
    válido, cria o vínculo e não consome de novo."""
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'X')"), {"t": tid}
        )
        uid = (
            await c.execute(
                text(
                    "INSERT INTO usuarios (tenant_id, email, senha_hash, nome, papel) "
                    "VALUES (:t, 'a@b.com', 'h', 'A', 'dono') RETURNING id"
                ),
                {"t": tid},
            )
        ).scalar()
        conta = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": tid},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO codigos_pareamento "
                "(tenant_id, usuario_id, conta_padrao_id, codigo, expira_em) "
                "VALUES (:t, :u, :c, '123456', now() + interval '10 minutes')"
            ),
            {"t": tid, "u": uid, "c": conta},
        )

    # Chamada pelo role restrito financas_app (tem GRANT EXECUTE).
    async with app_engine.begin() as c:
        vinculado = (
            await c.execute(
                text("SELECT tenant_id FROM whatsapp_consumir_codigo('123456', '5511888880000')")
            )
        ).scalar()
        assert vinculado == tid
        # Segunda vez: código já usado -> 0 linhas.
        de_novo = (
            await c.execute(
                text("SELECT tenant_id FROM whatsapp_consumir_codigo('123456', '5511888880000')")
            )
        ).fetchone()
        assert de_novo is None

    async with admin_engine.connect() as c:
        canal = (
            await c.execute(
                text(
                    "SELECT tenant_id, conta_padrao_id, ativo FROM canais_whatsapp "
                    "WHERE telefone = '5511888880000'"
                )
            )
        ).fetchone()
    assert canal.tenant_id == tid
    assert canal.conta_padrao_id == conta
    assert canal.ativo is True
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `cd backend && pytest tests/test_whatsapp_db.py -v`
Expected: FAIL — tabelas/funções não existem (erro de relação/função inexistente na criação do banco de teste).

- [ ] **Step 3: Escrever a migration**

Crie `backend/alembic/versions/2026_07_16_d4e1c2b3a5f6-canais_whatsapp_e_bot.py`:

```python
"""canais de whatsapp, codigos de pareamento e conversas do bot

Revision ID: d4e1c2b3a5f6
Revises: ab9252316b34
Create Date: 2026-07-16 10:00:00.000000-03:00

Tres tabelas (todas com RLS tenant_isolation, mesmo molde de transacoes) e
duas funcoes SECURITY DEFINER pre-tenant (mesma blindagem das funcoes de auth):
resolver o canal a partir do telefone e consumir um codigo de pareamento.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "d4e1c2b3a5f6"
down_revision: Union[str, None] = "ab9252316b34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TENANT_EXPR = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"
_TABELAS = ["canais_whatsapp", "codigos_pareamento", "conversas_bot"]


def upgrade() -> None:
    # ─── Tabelas ──────────────────────────────────
    op.execute(
        """
        CREATE TABLE canais_whatsapp (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            telefone varchar(20) NOT NULL UNIQUE,
            conta_padrao_id uuid NOT NULL REFERENCES contas(id) ON DELETE CASCADE,
            ativo boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        """
    )
    op.execute("CREATE INDEX ix_canais_whatsapp_tenant_id ON canais_whatsapp(tenant_id);")

    op.execute(
        """
        CREATE TABLE codigos_pareamento (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            usuario_id uuid NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            conta_padrao_id uuid NOT NULL REFERENCES contas(id) ON DELETE CASCADE,
            codigo varchar(6) NOT NULL,
            expira_em timestamptz NOT NULL,
            usado_em timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        """
    )
    op.execute("CREATE INDEX ix_codigos_pareamento_tenant_id ON codigos_pareamento(tenant_id);")
    op.execute("CREATE INDEX ix_codigos_pareamento_codigo ON codigos_pareamento(codigo);")

    op.execute(
        """
        CREATE TABLE conversas_bot (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            telefone varchar(20) NOT NULL UNIQUE,
            estado varchar(30) NOT NULL DEFAULT 'sem_pendencia',
            intencao jsonb,
            expira_em timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_conversas_bot_estado
                CHECK (estado IN ('sem_pendencia', 'aguardando_confirmacao'))
        );
        """
    )
    op.execute("CREATE INDEX ix_conversas_bot_tenant_id ON conversas_bot(tenant_id);")

    # ─── Grants p/ o role da aplicacao (tabelas novas nao herdam grant antigo) ──
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON "
        "canais_whatsapp, codigos_pareamento, conversas_bot TO financas_app;"
    )

    # ─── RLS: isolamento por tenant ───────────────
    for tabela in _TABELAS:
        op.execute(f"ALTER TABLE {tabela} ENABLE ROW LEVEL SECURITY;")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {tabela} "
            f"USING (tenant_id = {_TENANT_EXPR}) "
            f"WITH CHECK (tenant_id = {_TENANT_EXPR});"
        )

    # ─── Funcao pre-tenant: resolver canal por telefone ──
    op.execute(
        """
        CREATE OR REPLACE FUNCTION whatsapp_resolver_canal(p_telefone text)
        RETURNS TABLE (tenant_id uuid, conta_padrao_id uuid, ativo boolean)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
            SELECT tenant_id, conta_padrao_id, ativo
            FROM public.canais_whatsapp
            WHERE telefone = p_telefone;
        $fn$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION whatsapp_resolver_canal(text) FROM PUBLIC;")
    op.execute("GRANT EXECUTE ON FUNCTION whatsapp_resolver_canal(text) TO financas_app;")

    # ─── Funcao pre-tenant: consumir codigo e criar vinculo (atomica) ──
    op.execute(
        """
        CREATE OR REPLACE FUNCTION whatsapp_consumir_codigo(
            p_codigo text, p_telefone text
        )
        RETURNS TABLE (tenant_id uuid)
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
        DECLARE
            v_id uuid;
            v_tenant_id uuid;
            v_conta_id uuid;
        BEGIN
            SELECT c.id, c.tenant_id, c.conta_padrao_id
              INTO v_id, v_tenant_id, v_conta_id
            FROM public.codigos_pareamento c
            WHERE c.codigo = p_codigo
              AND c.usado_em IS NULL
              AND c.expira_em > now()
            ORDER BY c.created_at DESC
            LIMIT 1
            FOR UPDATE;

            IF v_id IS NULL THEN
                RETURN;  -- invalido / expirado / ja usado -> 0 linhas
            END IF;

            UPDATE public.codigos_pareamento
            SET usado_em = now(), updated_at = now()
            WHERE id = v_id;

            INSERT INTO public.canais_whatsapp
                (tenant_id, telefone, conta_padrao_id, ativo)
            VALUES (v_tenant_id, p_telefone, v_conta_id, true)
            ON CONFLICT (telefone) DO UPDATE
                SET tenant_id = EXCLUDED.tenant_id,
                    conta_padrao_id = EXCLUDED.conta_padrao_id,
                    ativo = true,
                    updated_at = now();

            RETURN QUERY SELECT v_tenant_id;
        END;
        $fn$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION whatsapp_consumir_codigo(text, text) FROM PUBLIC;"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION whatsapp_consumir_codigo(text, text) TO financas_app;"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS whatsapp_consumir_codigo(text, text);")
    op.execute("DROP FUNCTION IF EXISTS whatsapp_resolver_canal(text);")
    for tabela in _TABELAS:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {tabela};")
    op.execute("DROP TABLE IF EXISTS conversas_bot;")
    op.execute("DROP TABLE IF EXISTS codigos_pareamento;")
    op.execute("DROP TABLE IF EXISTS canais_whatsapp;")
```

- [ ] **Step 4: Incluir as tabelas novas na limpeza entre testes**

Em `backend/tests/conftest.py`, no fixture `_limpa_dados`, troque a lista do loop (atualmente começa com `"transacoes", "faturas", ...`) para deletar as três tabelas novas antes de `contas`/`usuarios`/`tenants`:

```python
        for tabela in [
            "conversas_bot", "codigos_pareamento", "canais_whatsapp",
            "transacoes", "faturas", "orcamentos", "parcelamentos",
            "recorrencias", "contas",
        ]:
            await c.execute(text(f"DELETE FROM {tabela}"))
```

- [ ] **Step 5: Rodar o teste e ver passar**

Run: `cd backend && pytest tests/test_whatsapp_db.py -v`
Expected: PASS (4 passed). O `conftest` recria e migra `financas_test_db`, aplicando a nova migration.

- [ ] **Step 6: Verificar que a suíte inteira segue verde**

Run: `cd backend && pytest -q`
Expected: todos os testes passam (a migration nova não quebra os existentes).

- [ ] **Step 7: Commit**

```bash
git add backend/alembic/versions/2026_07_16_d4e1c2b3a5f6-canais_whatsapp_e_bot.py backend/tests/conftest.py backend/tests/test_whatsapp_db.py
git commit -m "feat: migration de canais de whatsapp, codigos de pareamento e conversas do bot"
```

---

### Task 3: Models ORM (sincronizar Base.metadata)

**Files:**
- Create: `backend/app/models/canal_whatsapp.py`
- Create: `backend/app/models/codigo_pareamento.py`
- Create: `backend/app/models/conversa_bot.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/test_models_whatsapp.py`

**Interfaces:**
- Consumes: `Base`, `UUIDMixin`, `TimestampMixin`.
- Produces: models `CanalWhatsapp`, `CodigoPareamento`, `ConversaBot` registrados em `Base.metadata` (evita que um `alembic autogenerate` futuro gere `DROP TABLE`).

- [ ] **Step 1: Escrever o teste dos models**

Crie `backend/tests/test_models_whatsapp.py`:

```python
"""Os models novos estão registrados em Base.metadata com os tablenames certos."""

from app.core.database import Base


def test_models_registrados():
    tabelas = set(Base.metadata.tables.keys())
    assert {"canais_whatsapp", "codigos_pareamento", "conversas_bot"} <= tabelas


def test_import_dos_models():
    from app.models import CanalWhatsapp, CodigoPareamento, ConversaBot

    assert CanalWhatsapp.__tablename__ == "canais_whatsapp"
    assert CodigoPareamento.__tablename__ == "codigos_pareamento"
    assert ConversaBot.__tablename__ == "conversas_bot"
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `cd backend && pytest tests/test_models_whatsapp.py -v`
Expected: FAIL com `ImportError: cannot import name 'CanalWhatsapp'`.

- [ ] **Step 3: Criar os três models**

`backend/app/models/canal_whatsapp.py`:

```python
"""canal_whatsapp.py — Vínculo telefone↔tenant do bot de WhatsApp.

telefone é UNIQUE global (a resolução inbound acha o tenant só pelo número).
"""

import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class CanalWhatsapp(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "canais_whatsapp"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    telefone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    conta_padrao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contas.id", ondelete="CASCADE"),
        nullable=False,
    )
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
```

> Todos os três models importam `ForeignKey` de `sqlalchemy` (linha de import já inclusa em cada bloco). Confira ao copiar.

`backend/app/models/codigo_pareamento.py`:

```python
"""codigo_pareamento.py — Código de 6 dígitos que vincula um telefone a um tenant.

Gerado no app (autenticado); consumido pelo canal (pré-tenant) via função
SECURITY DEFINER. Single-use (usado_em) e efêmero (expira_em).
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class CodigoPareamento(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "codigos_pareamento"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    conta_padrao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contas.id", ondelete="CASCADE"),
        nullable=False,
    )
    codigo: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    expira_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    usado_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
```

`backend/app/models/conversa_bot.py`:

```python
"""conversa_bot.py — Estado da máquina de confirmação, por telefone.

Um registro por telefone. estado alterna entre sem_pendencia e
aguardando_confirmacao; intencao guarda a transação pendente (JSONB).
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class ConversaBot(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "conversas_bot"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('sem_pendencia', 'aguardando_confirmacao')",
            name="ck_conversas_bot_estado",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    telefone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    estado: Mapped[str] = mapped_column(
        String(30), nullable=False, default="sem_pendencia"
    )
    intencao: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    expira_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
```

- [ ] **Step 4: Registrar os models no __init__**

Em `backend/app/models/__init__.py`, adicione os imports e os nomes ao `__all__`:

```python
from app.models.canal_whatsapp import CanalWhatsapp
from app.models.codigo_pareamento import CodigoPareamento
from app.models.categoria import Categoria
from app.models.conta import Conta
from app.models.conversa_bot import ConversaBot
from app.models.fatura import Fatura
from app.models.orcamento import Orcamento
from app.models.parcelamento import Parcelamento
from app.models.recorrencia import Recorrencia
from app.models.tag import Tag
from app.models.tenant import Tenant
from app.models.transacao import Transacao
from app.models.transacao_tag import TransacaoTag
from app.models.usuario import Usuario

__all__ = [
    "Tenant", "Usuario", "Conta", "Categoria",
    "Parcelamento", "Recorrencia", "Fatura", "Transacao", "Orcamento",
    "Tag", "TransacaoTag",
    "CanalWhatsapp", "CodigoPareamento", "ConversaBot",
]
```

- [ ] **Step 5: Rodar o teste e ver passar**

Run: `cd backend && pytest tests/test_models_whatsapp.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add backend/app/models/canal_whatsapp.py backend/app/models/codigo_pareamento.py backend/app/models/conversa_bot.py backend/app/models/__init__.py backend/tests/test_models_whatsapp.py
git commit -m "feat: models orm de canal, codigo de pareamento e conversa do bot"
```

---

### Task 4: Extrator — contrato, fake e adapter OpenAI

**Files:**
- Create: `backend/app/services/whatsapp_extrator.py`
- Test: `backend/tests/test_whatsapp_extrator.py`

**Interfaces:**
- Consumes: `settings.OPENAI_API_KEY`, `settings.OPENAI_MODEL`.
- Produces:
  - `@dataclass ContextoExtracao(categorias: list[dict], conta_padrao: str, hoje: date)`
  - `@dataclass IntencaoExtraida(tipo: str, valor: str, descricao: str, categoria: str | None, data: str)`
  - `@dataclass ResultadoExtracao(entendeu: bool, intencao: IntencaoExtraida | None = None)`
  - `class Extrator(Protocol)` com `async def extrair(self, texto: str, contexto: ContextoExtracao) -> ResultadoExtracao`
  - `class ExtratorFake` (regras determinísticas, sem rede)
  - `class ExtratorOpenAI(api_key: str, model: str)`
  - `def get_extrator() -> Extrator` (dependency FastAPI; 503 se `OPENAI_API_KEY` vazio)

- [ ] **Step 1: Escrever o teste do ExtratorFake**

Crie `backend/tests/test_whatsapp_extrator.py`:

```python
"""Contrato do Extrator, exercitado pelo ExtratorFake (determinístico)."""

from datetime import date

from app.services.whatsapp_extrator import (
    ContextoExtracao,
    ExtratorFake,
)

_CTX = ContextoExtracao(
    categorias=[{"nome": "Alimentação", "tipo": "despesa"}],
    conta_padrao="Carteira",
    hoje=date(2026, 7, 16),
)


async def test_fake_reconhece_despesa():
    r = await ExtratorFake().extrair("gastei 50 no mercado", _CTX)
    assert r.entendeu
    assert r.intencao.tipo == "despesa"
    assert r.intencao.valor == "50.00"
    assert r.intencao.data == "2026-07-16"


async def test_fake_reconhece_receita_com_virgula():
    r = await ExtratorFake().extrair("recebi 1234,50 de salário", _CTX)
    assert r.entendeu
    assert r.intencao.tipo == "receita"
    assert r.intencao.valor == "1234.50"


async def test_fake_nao_entende_conversa_solta():
    r = await ExtratorFake().extrair("oi, tudo bem?", _CTX)
    assert not r.entendeu
    assert r.intencao is None
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `cd backend && pytest tests/test_whatsapp_extrator.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.services.whatsapp_extrator'`.

- [ ] **Step 3: Implementar o módulo do Extrator**

Crie `backend/app/services/whatsapp_extrator.py`:

```python
"""whatsapp_extrator.py — Interface de extração de transações + implementações.

O serviço de conversa depende só da interface `Extrator`. Em produção usa a API
de LLM (OpenAI, structured outputs); nos testes usa `ExtratorFake`
(determinístico, sem rede).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

from fastapi import HTTPException, status
from pydantic import BaseModel

from app.core.config import settings


# ─── Contrato ─────────────────────────────────
@dataclass
class ContextoExtracao:
    categorias: list[dict]  # [{"nome": str, "tipo": "despesa"|"receita"}]
    conta_padrao: str
    hoje: date


@dataclass
class IntencaoExtraida:
    tipo: str            # "despesa" | "receita"
    valor: str           # decimal serializado com 2 casas (ex.: "50.00")
    descricao: str
    categoria: str | None
    data: str            # "YYYY-MM-DD"


@dataclass
class ResultadoExtracao:
    entendeu: bool
    intencao: IntencaoExtraida | None = None


class Extrator(Protocol):
    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao: ...


def _valor_2dp(bruto: str | float) -> str:
    return str(Decimal(str(bruto)).quantize(Decimal("0.01")))


# ─── Fake (testes) ────────────────────────────
class ExtratorFake:
    """Regras mínimas para exercitar a máquina de estado sem rede."""

    _DESPESA = re.compile(r"\b(gastei|paguei|comprei)\s+(\d+(?:[.,]\d+)?)")
    _RECEITA = re.compile(r"\b(recebi|ganhei)\s+(\d+(?:[.,]\d+)?)")

    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao:
        baixo = texto.lower()
        for tipo, padrao in (("despesa", self._DESPESA), ("receita", self._RECEITA)):
            m = padrao.search(baixo)
            if m:
                valor = _valor_2dp(m.group(2).replace(",", "."))
                return ResultadoExtracao(
                    entendeu=True,
                    intencao=IntencaoExtraida(
                        tipo=tipo,
                        valor=valor,
                        descricao=texto[:200],
                        categoria=None,
                        data=contexto.hoje.isoformat(),
                    ),
                )
        return ResultadoExtracao(entendeu=False)


# ─── OpenAI (produção) ────────────────────────
class _SaidaLLM(BaseModel):
    entendeu: bool
    tipo: Literal["despesa", "receita"] | None = None
    valor: float | None = None
    descricao: str | None = None
    categoria: str | None = None
    data: str | None = None  # "YYYY-MM-DD"


def _prompt_sistema(contexto: ContextoExtracao) -> str:
    nomes = ", ".join(
        f"{c['nome']} ({c['tipo']})" for c in contexto.categorias
    ) or "nenhuma"
    return (
        "Você extrai UMA transação financeira de uma mensagem em português. "
        "Se a mensagem não descreve um gasto ou recebimento, responda "
        "entendeu=false. Caso contrário, entendeu=true e preencha: tipo "
        "('despesa' ou 'receita'), valor (número positivo), descricao (curta), "
        "categoria (escolha UMA da lista, pelo nome exato, ou null), data "
        "(YYYY-MM-DD; use a data de hoje se não houver menção). "
        f"Hoje é {contexto.hoje.isoformat()}. "
        f"Categorias disponíveis: {nomes}. "
        f"Conta padrão: {contexto.conta_padrao}."
    )


class ExtratorOpenAI:
    def __init__(self, api_key: str, model: str) -> None:
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao:
        try:
            completion = await self._client.chat.completions.parse(
                model=self._model,
                temperature=0,
                messages=[
                    {"role": "system", "content": _prompt_sistema(contexto)},
                    {"role": "user", "content": texto},
                ],
                response_format=_SaidaLLM,
            )
            parsed = completion.choices[0].message.parsed
        except Exception:
            # Falha de rede/timeout/parse -> trata como "não entendi".
            return ResultadoExtracao(entendeu=False)

        if (
            parsed is None
            or not parsed.entendeu
            or parsed.tipo is None
            or parsed.valor is None
            or parsed.valor <= 0
        ):
            return ResultadoExtracao(entendeu=False)

        descricao = (parsed.descricao or "").strip()[:200] or "Registro via WhatsApp"
        return ResultadoExtracao(
            entendeu=True,
            intencao=IntencaoExtraida(
                tipo=parsed.tipo,
                valor=_valor_2dp(parsed.valor),
                descricao=descricao,
                categoria=(parsed.categoria or None),
                data=(parsed.data or contexto.hoje.isoformat()),
            ),
        )


def get_extrator() -> Extrator:
    """Dependency FastAPI: o extrator de produção. Os testes sobrescrevem."""
    if not settings.OPENAI_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Extrator LLM não configurado.",
        )
    return ExtratorOpenAI(settings.OPENAI_API_KEY, settings.OPENAI_MODEL)
```

- [ ] **Step 4: Rodar o teste e ver passar**

Run: `cd backend && pytest tests/test_whatsapp_extrator.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/whatsapp_extrator.py backend/tests/test_whatsapp_extrator.py
git commit -m "feat: interface de extracao de transacoes com adapter openai e fake"
```

---

### Task 5: Domínio puro da conversa (helpers testáveis)

**Files:**
- Create: `backend/app/services/whatsapp_dominio.py`
- Test: `backend/tests/test_whatsapp_dominio.py`

**Interfaces:**
- Consumes: nada (funções puras).
- Produces:
  - `def normaliza_telefone(bruto: str) -> str` (só dígitos)
  - `def classificar_confirmacao(texto: str) -> Literal["sim", "nao", "outra"]`
  - `def derivar_sentido(tipo: str) -> str` (`despesa→saida`, `receita→entrada`)
  - `def mapear_categoria(nome: str | None, tipo: str, categorias: list[dict]) -> uuid.UUID | None` — `categorias` = `[{"id","nome","tipo"}]`; casa por nome sem acento/caixa dentro do mesmo `tipo`.
  - `def extrair_codigo(texto: str) -> str | None` (retorna 6 dígitos ou None)
  - `def resumo_intencao(intencao: dict) -> str`

- [ ] **Step 1: Escrever os testes dos helpers**

Crie `backend/tests/test_whatsapp_dominio.py`:

```python
"""Helpers puros do domínio da conversa do bot."""

import uuid

from app.services.whatsapp_dominio import (
    classificar_confirmacao,
    derivar_sentido,
    extrair_codigo,
    mapear_categoria,
    normaliza_telefone,
    resumo_intencao,
)


def test_normaliza_telefone_tira_tudo_menos_digito():
    assert normaliza_telefone("+55 (11) 99999-0000") == "5511999990000"


def test_classificar_confirmacao():
    assert classificar_confirmacao("Sim") == "sim"
    assert classificar_confirmacao("ok, pode") == "sim"
    assert classificar_confirmacao("não") == "nao"
    assert classificar_confirmacao("cancela") == "nao"
    assert classificar_confirmacao("na verdade foi 60") == "outra"


def test_derivar_sentido():
    assert derivar_sentido("despesa") == "saida"
    assert derivar_sentido("receita") == "entrada"


def test_mapear_categoria_casa_sem_acento_e_caixa():
    cid = uuid.uuid4()
    cats = [
        {"id": cid, "nome": "Alimentação", "tipo": "despesa"},
        {"id": uuid.uuid4(), "nome": "Salário", "tipo": "receita"},
    ]
    assert mapear_categoria("alimentacao", "despesa", cats) == cid
    assert mapear_categoria("Alimentação", "despesa", cats) == cid


def test_mapear_categoria_sem_correspondencia_retorna_none():
    cats = [{"id": uuid.uuid4(), "nome": "Lazer", "tipo": "despesa"}]
    assert mapear_categoria("Viagem", "despesa", cats) is None
    assert mapear_categoria(None, "despesa", cats) is None
    # nome existe mas em tipo diferente -> não casa
    assert mapear_categoria("Lazer", "receita", cats) is None


def test_extrair_codigo():
    assert extrair_codigo("123456") == "123456"
    assert extrair_codigo("meu código é 654321 ok") == "654321"
    assert extrair_codigo("gastei 50") is None  # menos de 6 dígitos


def test_resumo_intencao():
    r = resumo_intencao(
        {"tipo": "despesa", "valor": "50.00", "descricao": "mercado", "data": "2026-07-16"}
    )
    assert "50.00" in r and "mercado" in r
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run: `cd backend && pytest tests/test_whatsapp_dominio.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'app.services.whatsapp_dominio'`.

- [ ] **Step 3: Implementar os helpers**

Crie `backend/app/services/whatsapp_dominio.py`:

```python
"""whatsapp_dominio.py — Funções puras da conversa do bot (sem I/O).

Isoladas para serem testáveis sem banco nem rede. O serviço (whatsapp_service)
orquestra estas funções com o estado persistido.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from typing import Literal

_SENTIDO_POR_TIPO = {"despesa": "saida", "receita": "entrada"}

_AFIRMA = {"sim", "s", "ok", "okay", "isso", "confirma", "confirmar", "pode", "claro", "👍"}
_NEGA = {"nao", "n", "cancela", "cancelar", "errado", "nega", "negativo"}


def _sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normaliza_telefone(bruto: str) -> str:
    return re.sub(r"\D", "", bruto or "")


def classificar_confirmacao(texto: str) -> Literal["sim", "nao", "outra"]:
    palavras = set(_sem_acento((texto or "").lower()).split())
    if palavras & _AFIRMA:
        return "sim"
    if palavras & _NEGA:
        return "nao"
    return "outra"


def derivar_sentido(tipo: str) -> str:
    return _SENTIDO_POR_TIPO[tipo]


def mapear_categoria(
    nome: str | None, tipo: str, categorias: list[dict]
) -> uuid.UUID | None:
    if not nome:
        return None
    alvo = _sem_acento(nome.strip().lower())
    for cat in categorias:
        if cat["tipo"] == tipo and _sem_acento(cat["nome"].strip().lower()) == alvo:
            return cat["id"]
    return None


def extrair_codigo(texto: str) -> str | None:
    m = re.search(r"\b(\d{6})\b", texto or "")
    return m.group(1) if m else None


def resumo_intencao(intencao: dict) -> str:
    tipo = intencao.get("tipo", "?")
    valor = intencao.get("valor", "?")
    descricao = intencao.get("descricao", "")
    data = intencao.get("data", "")
    return f"{tipo} de R$ {valor} — {descricao} ({data})"
```

> Nota sobre `extrair_codigo`: usa a fronteira `\b\d{6}\b`, então "gastei 50" (2 dígitos) não casa, mas "123456" casa. Um texto de gasto que contenha 6 dígitos seguidos só chega aqui quando o telefone **não** está vinculado (fluxo de onboarding) — nesse estado, interpretar 6 dígitos como código é o comportamento desejado.

- [ ] **Step 4: Rodar o teste e ver passar**

Run: `cd backend && pytest tests/test_whatsapp_dominio.py -v`
Expected: PASS (7 passed).

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/whatsapp_dominio.py backend/tests/test_whatsapp_dominio.py
git commit -m "feat: helpers puros da conversa do bot de whatsapp"
```

---

### Task 6: Serviço de conversa, schemas, endpoints e integração e2e

**Files:**
- Create: `backend/app/schemas/whatsapp.py`
- Create: `backend/app/services/whatsapp_service.py`
- Create: `backend/app/api/v1/whatsapp.py`
- Modify: `backend/app/main.py` (registrar o router)
- Test: `backend/tests/test_whatsapp_api.py`

**Interfaces:**
- Consumes: `get_db` (bruto/pré-tenant), `get_db_com_tenant`, `obter_usuario_atual`, `aplicar_tenant`, `Extrator`/`get_extrator`, helpers de `whatsapp_dominio`.
- Produces:
  - `async def processar_mensagem(db, extrator, telefone, texto) -> str` (orquestra resolução + onboarding + máquina de estado).
  - Router `/api/v1/whatsapp`: `POST /parear`, `GET /canal`, `DELETE /canal`, `POST /simulacao`.

- [ ] **Step 1: Escrever os testes de integração (e2e pelo canal simulado)**

Crie `backend/tests/test_whatsapp_api.py`:

```python
"""Fluxo completo do bot pelo canal simulado (Extrator fake injetado)."""

import uuid

import pytest_asyncio
from sqlalchemy import text

_HDR_SIM = {"X-Simulacao-Secret": "test-simulacao-secret"}
_TEL = "5511999990000"


@pytest_asyncio.fixture
async def client_bot(client):
    """client + Extrator fake injetado (sem rede)."""
    from app.main import app
    from app.services.whatsapp_extrator import ExtratorFake, get_extrator

    app.dependency_overrides[get_extrator] = lambda: ExtratorFake()
    yield client
    # o fixture `client` limpa todos os overrides no teardown dele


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


async def _parear(client_bot, usuario, conta_id) -> str:
    r = await client_bot.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(conta_id)},
        headers=usuario["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["codigo"]


async def test_parear_exige_autenticacao(client_bot):
    r = await client_bot.post(
        "/api/v1/whatsapp/parear", json={"conta_padrao_id": str(uuid.uuid4())}
    )
    assert r.status_code == 401


async def test_parear_conta_de_outro_tenant_404(client_bot, usuario):
    r = await client_bot.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(uuid.uuid4())},
        headers=usuario["headers"],
    )
    assert r.status_code == 404


async def test_simulacao_sem_segredo_401(client_bot):
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao", json={"telefone": _TEL, "texto": "oi"}
    )
    assert r.status_code == 401


async def test_fluxo_completo_grava_transacao(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)

    # 1) telefone ainda não vinculado: envia o código -> conecta
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    assert r.status_code == 200, r.text
    assert "conectado" in r.json()["resposta"].lower()

    # 2) mensagem de gasto -> pede confirmação
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "gastei 50 no mercado"},
        headers=_HDR_SIM,
    )
    assert "confirma" in r.json()["resposta"].lower()

    # 3) confirma -> grava
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "sim"},
        headers=_HDR_SIM,
    )
    assert "registrado" in r.json()["resposta"].lower()

    async with admin_engine.connect() as c:
        n = (
            await c.execute(
                text(
                    "SELECT count(*) FROM transacoes "
                    "WHERE tenant_id = :t AND tipo = 'despesa' AND valor = 50"
                ),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
    assert n == 1


async def test_negacao_descarta(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "gastei 50 no mercado"},
        headers=_HDR_SIM,
    )
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "não"},
        headers=_HDR_SIM,
    )
    assert "descart" in r.json()["resposta"].lower()

    async with admin_engine.connect() as c:
        n = (
            await c.execute(
                text("SELECT count(*) FROM transacoes WHERE tenant_id = :t"),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
    assert n == 0


async def test_mensagem_nao_entendida_orienta(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "bom dia"},
        headers=_HDR_SIM,
    )
    assert "não entendi" in r.json()["resposta"].lower()


async def test_simulacao_bloqueada_em_producao(client_bot, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AMBIENTE", "prod")
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "oi"},
        headers=_HDR_SIM,
    )
    assert r.status_code == 404


async def test_status_e_despareamento(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    r = await client_bot.get("/api/v1/whatsapp/canal", headers=usuario["headers"])
    assert r.status_code == 200 and r.json()["conectado"] is True

    r = await client_bot.delete("/api/v1/whatsapp/canal", headers=usuario["headers"])
    assert r.status_code == 204

    r = await client_bot.get("/api/v1/whatsapp/canal", headers=usuario["headers"])
    assert r.json()["conectado"] is False
```

- [ ] **Step 2: Rodar os testes e ver falhar**

Run: `cd backend && pytest tests/test_whatsapp_api.py -v`
Expected: FAIL — rotas `/api/v1/whatsapp/*` inexistentes (404 em tudo, incluindo os que esperam 401/201).

- [ ] **Step 3: Criar os schemas**

Crie `backend/app/schemas/whatsapp.py`:

```python
"""whatsapp.py — Schemas Pydantic (v2) do fluxo de WhatsApp."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PareamentoRequest(BaseModel):
    conta_padrao_id: uuid.UUID


class PareamentoResponse(BaseModel):
    codigo: str
    expira_em: datetime


class CanalStatus(BaseModel):
    conectado: bool
    telefone: str | None = None
    conta_padrao_id: uuid.UUID | None = None
    ativo: bool | None = None


class SimulacaoRequest(BaseModel):
    telefone: str = Field(min_length=1, max_length=30)
    texto: str = Field(min_length=1, max_length=1000)


class SimulacaoResponse(BaseModel):
    resposta: str
```

- [ ] **Step 4: Implementar o serviço de conversa**

Crie `backend/app/services/whatsapp_service.py`:

```python
"""whatsapp_service.py — Orquestração da conversa do bot.

Resolve o telefone -> tenant (função SECURITY DEFINER, pré-tenant), aplica o
RLS e roda a máquina de estado (sem_pendencia / aguardando_confirmacao). Toda
query de negócio aqui já corre sob `app.current_tenant` setado.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import aplicar_tenant
from app.services.whatsapp_dominio import (
    classificar_confirmacao,
    derivar_sentido,
    extrair_codigo,
    mapear_categoria,
    normaliza_telefone,
    resumo_intencao,
)
from app.services.whatsapp_extrator import ContextoExtracao, Extrator

_TZ = ZoneInfo("America/Sao_Paulo")
_TENANT_EXPR = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"

_MSG_ONBOARDING = (
    "Envie o código de 6 dígitos gerado no app "
    "(Configurações → Conectar WhatsApp)."
)
_MSG_CODIGO_INVALIDO = "Código inválido ou expirado. Gere um novo no app."
_MSG_CONECTADO = (
    "WhatsApp conectado ✓ Agora é só mandar seus gastos, "
    "ex.: 'gastei 50 no mercado'."
)
_MSG_NAO_ENTENDI = "Não entendi. Tente algo como 'gastei 50 no mercado'."


def _hoje() -> date:
    from datetime import datetime

    return datetime.now(_TZ).date()


def _como_dict(valor) -> dict:
    return valor if isinstance(valor, dict) else json.loads(valor)


async def processar_mensagem(
    db: AsyncSession, extrator: Extrator, telefone: str, texto: str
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
    return await _fluxo_mensagem(db, extrator, telefone, canal.conta_padrao_id, texto)


async def _onboarding(db: AsyncSession, telefone: str, texto: str) -> str:
    codigo = extrair_codigo(texto)
    if codigo is None:
        return _MSG_ONBOARDING
    row = (
        await db.execute(
            text("SELECT tenant_id FROM whatsapp_consumir_codigo(:c, :t)"),
            {"c": codigo, "t": telefone},
        )
    ).fetchone()
    return _MSG_CONECTADO if row is not None else _MSG_CODIGO_INVALIDO


async def _fluxo_mensagem(
    db: AsyncSession, extrator: Extrator, telefone: str, conta_padrao_id, texto: str
) -> str:
    conversa = (
        await db.execute(
            text(
                "SELECT estado, intencao, (expira_em > now()) AS valida "
                "FROM conversas_bot WHERE telefone = :t"
            ),
            {"t": telefone},
        )
    ).fetchone()
    pendente = (
        conversa is not None
        and conversa.estado == "aguardando_confirmacao"
        and conversa.valida
    )

    if pendente:
        decisao = classificar_confirmacao(texto)
        if decisao == "sim":
            intencao = _como_dict(conversa.intencao)
            await _gravar_transacao(db, conta_padrao_id, intencao)
            await _limpar_pendencia(db, telefone)
            return f"Registrado ✓ {resumo_intencao(intencao)}"
        if decisao == "nao":
            await _limpar_pendencia(db, telefone)
            return "Ok, descartei."
        # "outra" -> cai para re-extração abaixo.

    contexto = await _montar_contexto(db, conta_padrao_id)
    resultado = await extrator.extrair(texto, contexto)
    if not resultado.entendeu:
        if pendente:
            resumo = resumo_intencao(_como_dict(conversa.intencao))
            return f"Não entendi. Você confirma: {resumo}? (sim/não)"
        return _MSG_NAO_ENTENDI

    intencao = {
        "tipo": resultado.intencao.tipo,
        "valor": resultado.intencao.valor,
        "descricao": resultado.intencao.descricao,
        "categoria": resultado.intencao.categoria,
        "data": resultado.intencao.data,
    }
    await _salvar_pendencia(db, telefone, intencao)
    return f"{resumo_intencao(intencao)}\nConfirma? (sim/não)"


async def _montar_contexto(db: AsyncSession, conta_padrao_id) -> ContextoExtracao:
    categorias = [
        {"nome": r.nome, "tipo": r.tipo}
        for r in (
            await db.execute(text("SELECT nome, tipo FROM categorias"))
        ).fetchall()
    ]
    conta_nome = (
        await db.execute(
            text("SELECT nome FROM contas WHERE id = :id"), {"id": conta_padrao_id}
        )
    ).scalar() or ""
    return ContextoExtracao(
        categorias=categorias, conta_padrao=conta_nome, hoje=_hoje()
    )


async def _categorias_com_id(db: AsyncSession) -> list[dict]:
    return [
        {"id": r.id, "nome": r.nome, "tipo": r.tipo}
        for r in (
            await db.execute(text("SELECT id, nome, tipo FROM categorias"))
        ).fetchall()
    ]


async def _gravar_transacao(db: AsyncSession, conta_padrao_id, intencao: dict) -> None:
    categorias = await _categorias_com_id(db)
    categoria_id = mapear_categoria(
        intencao.get("categoria"), intencao["tipo"], categorias
    )
    await db.execute(
        text(
            "INSERT INTO transacoes "
            "(tenant_id, conta_id, categoria_id, tipo, sentido, valor, data, descricao) "
            "VALUES ("
            f"  {_TENANT_EXPR}, :conta, :categoria, :tipo, :sentido, :valor, "
            "  :data, :descricao"
            ")"
        ),
        {
            "conta": conta_padrao_id,
            "categoria": categoria_id,
            "tipo": intencao["tipo"],
            "sentido": derivar_sentido(intencao["tipo"]),
            # asyncpg exige os tipos Python certos p/ numeric/date (a intenção
            # guarda ambos como string no JSONB).
            "valor": Decimal(intencao["valor"]),
            "data": date.fromisoformat(intencao["data"]),
            "descricao": intencao["descricao"],
        },
    )


async def _salvar_pendencia(db: AsyncSession, telefone: str, intencao: dict) -> None:
    await db.execute(
        text(
            "INSERT INTO conversas_bot "
            "(tenant_id, telefone, estado, intencao, expira_em, updated_at) "
            "VALUES ("
            f"  {_TENANT_EXPR}, :tel, 'aguardando_confirmacao', "
            "  :intencao::jsonb, now() + interval '15 minutes', now()"
            ") "
            "ON CONFLICT (telefone) DO UPDATE SET "
            "  estado = 'aguardando_confirmacao', "
            "  intencao = EXCLUDED.intencao, "
            "  expira_em = EXCLUDED.expira_em, "
            "  updated_at = now()"
        ),
        {"tel": telefone, "intencao": json.dumps(intencao)},
    )


async def _limpar_pendencia(db: AsyncSession, telefone: str) -> None:
    await db.execute(
        text(
            "UPDATE conversas_bot SET estado = 'sem_pendencia', intencao = NULL, "
            "expira_em = NULL, updated_at = now() WHERE telefone = :tel"
        ),
        {"tel": telefone},
    )
```

- [ ] **Step 5: Implementar o router**

Crie `backend/app/api/v1/whatsapp.py`:

```python
"""whatsapp.py — Rotas do bot (/api/v1/whatsapp).

parear/canal são autenticadas (JWT + RLS). simulacao é o canal de
desenvolvimento: pré-tenant (get_db bruto), bloqueada em produção (404) e
protegida por segredo compartilhado.
"""

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_db_com_tenant
from app.schemas.whatsapp import (
    CanalStatus,
    PareamentoRequest,
    PareamentoResponse,
    SimulacaoRequest,
    SimulacaoResponse,
)
from app.services.whatsapp_extrator import Extrator, get_extrator
from app.services.whatsapp_service import processar_mensagem

router = APIRouter()

_TENANT_EXPR = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"


@router.post(
    "/parear",
    response_model=PareamentoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def parear(
    payload: PareamentoRequest,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Gera um código de 6 dígitos (validade 10 min) para vincular um telefone.

    A conta é validada sob RLS: um id de outra tenant não é encontrado -> 404,
    nunca alcança o INSERT do código."""
    conta = (
        await db.execute(
            text("SELECT id FROM contas WHERE id = :id"),
            {"id": payload.conta_padrao_id},
        )
    ).scalar()
    if conta is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")

    codigo = f"{secrets.randbelow(1_000_000):06d}"
    row = (
        await db.execute(
            text(
                "INSERT INTO codigos_pareamento "
                "(tenant_id, usuario_id, conta_padrao_id, codigo, expira_em) "
                "VALUES ("
                f"  {_TENANT_EXPR}, "
                "  (SELECT id FROM usuarios WHERE tenant_id = "
                f"     {_TENANT_EXPR} ORDER BY created_at LIMIT 1), "
                "  :conta, :codigo, now() + interval '10 minutes'"
                ") RETURNING expira_em"
            ),
            {"conta": payload.conta_padrao_id, "codigo": codigo},
        )
    ).fetchone()
    return {"codigo": codigo, "expira_em": row.expira_em}


@router.get("/canal", response_model=CanalStatus)
async def status_canal(db: AsyncSession = Depends(get_db_com_tenant)):
    """Status do vínculo do tenant (o mais recente, se houver mais de um)."""
    row = (
        await db.execute(
            text(
                "SELECT telefone, conta_padrao_id, ativo FROM canais_whatsapp "
                "ORDER BY created_at DESC LIMIT 1"
            )
        )
    ).fetchone()
    if row is None:
        return {"conectado": False}
    return {
        "conectado": True,
        "telefone": row.telefone,
        "conta_padrao_id": row.conta_padrao_id,
        "ativo": row.ativo,
    }


@router.delete("/canal", status_code=status.HTTP_204_NO_CONTENT)
async def desparear(db: AsyncSession = Depends(get_db_com_tenant)):
    """Remove o(s) vínculo(s) do tenant. Idempotente (sem vínculo -> 204)."""
    await db.execute(text("DELETE FROM canais_whatsapp"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/simulacao", response_model=SimulacaoResponse)
async def simulacao(
    payload: SimulacaoRequest,
    x_simulacao_secret: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    extrator: Extrator = Depends(get_extrator),
):
    """Canal simulado (dev-only). Faz o papel do WhatsApp: recebe (telefone,
    texto) e devolve o que o bot responderia. Bloqueado em produção (404) e
    protegido por segredo compartilhado."""
    if settings.AMBIENTE == "prod":
        raise HTTPException(status_code=404, detail="Not Found")
    if (
        not settings.WHATSAPP_SIMULACAO_SECRET
        or x_simulacao_secret != settings.WHATSAPP_SIMULACAO_SECRET
    ):
        raise HTTPException(status_code=401, detail="Segredo inválido.")

    resposta = await processar_mensagem(
        db, extrator, payload.telefone, payload.texto
    )
    return {"resposta": resposta}
```

> Nota (decisão de implementação): a spec diz que o endpoint "não existe" em produção. Aqui ele é registrado sempre, mas responde **404 em produção** — do ponto de vista do cliente, indistinguível de rota inexistente, e testável via `monkeypatch` de `settings.AMBIENTE`. O segredo (`get_extrator` só é chamado depois dos guards? não: dependencies resolvem antes do corpo) — ver Step 7 se algum teste de guard falhar por causa da ordem de resolução das dependencies.

- [ ] **Step 6: Registrar o router no main.py**

Em `backend/app/main.py`, adicione o import junto aos outros routers (após a linha do `transacoes`):

```python
from app.api.v1 import whatsapp as whatsapp_router
```

E o `include_router` no bloco de rotas (após o `tags_router`):

```python
app.include_router(
    whatsapp_router.router, prefix="/api/v1/whatsapp", tags=["whatsapp"]
)
```

- [ ] **Step 7: Rodar os testes e ver passar**

Run: `cd backend && pytest tests/test_whatsapp_api.py -v`
Expected: PASS (todos).

Se `test_simulacao_sem_segredo_401` retornar 503 em vez de 401: é a ordem de resolução das dependencies (o FastAPI resolve `get_extrator` antes do corpo do handler, e sem `OPENAI_API_KEY` ele levanta 503 antes do check de segredo). Como os testes injetam o `ExtratorFake` via override, `get_extrator` não levanta — então o 401 é atingido normalmente. Não é preciso reordenar. (Em produção real, o guard de `AMBIENTE == "prod"` já barra com 404 antes de qualquer coisa observável.)

- [ ] **Step 8: Rodar a suíte inteira**

Run: `cd backend && pytest -q`
Expected: todos os testes verdes.

- [ ] **Step 9: Commit**

```bash
git add backend/app/schemas/whatsapp.py backend/app/services/whatsapp_service.py backend/app/api/v1/whatsapp.py backend/app/main.py backend/tests/test_whatsapp_api.py
git commit -m "feat: endpoints e servico de conversa do bot de whatsapp (canal simulado)"
```

---

## Verificação final da fatia

- [ ] `cd backend && pytest -q` — suíte inteira verde.
- [ ] **Smoke opcional (manual, fora do CI):** com `OPENAI_API_KEY` real no `.env`, subir a API (`uvicorn app.main:app`) e enviar via `curl` uma mensagem ao `POST /api/v1/whatsapp/simulacao` (com o header de segredo) para validar o `ExtratorOpenAI` de verdade. Não commitar chave nem output.
- [ ] Atualizar `README.md`: a linha de integração deve citar "API de LLM (IA)" genérico em vez de um provedor específico, se ainda não estiver assim.

## Fora do escopo desta fatia (não implementar aqui)

- Fatia 1b (frontend): tela de "Conectar WhatsApp" em Configurações — vira um plano próprio.
- Fase 2: webhook real da Meta Cloud API, rate limiting, categoria/conta reconhecidas por menção explícita.
