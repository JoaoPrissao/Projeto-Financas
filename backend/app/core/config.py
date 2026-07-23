"""
config.py — Configuracoes do sistema via variaveis de ambiente (.env).

Evolucao do Gerezin CRM:
- Gerezin usava os.getenv() espalhado pelo codigo
- Aqui centralizamos tudo em um unico objeto Settings
- Usa python-dotenv para carregar o .env

Referencia Gerezin: backend/security.py (SECRET_KEY, ADMIN_USERNAME)
                    backend/database.py (DATABASE_URL, DATABASE_URL_DEMO)
"""

import os
from dotenv import load_dotenv

# Carrega .env antes de tudo
load_dotenv()


class Settings:
    """Configuracoes centralizadas da aplicacao.

    Carregadas de variaveis de ambiente via .env.
    Validacao manual — se uma variavel obrigatoria estiver ausente,
    levanta RuntimeError no startup (fail-fast, igual ao Gerezin).
    """

    def __init__(self):
        # ─── Banco de dados ───────────────────────────
        self.DATABASE_URL: str = self._obrigatoria("DATABASE_URL")

        # URL do dono do banco (usada pelo Alembic; fallback p/ DATABASE_URL).
        self.DATABASE_URL_ADMIN: str = os.getenv(
            "DATABASE_URL_ADMIN", self.DATABASE_URL
        )

        # ─── Seguranca ────────────────────────────────
        self.SECRET_KEY: str = self._obrigatoria("SECRET_KEY")
        self.ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
        )
        self.REFRESH_TOKEN_EXPIRE_DAYS: int = int(
            os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7")
        )

        # ─── CORS ─────────────────────────────────────
        cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000")
        self.CORS_ORIGINS: list[str] = [
            origin.strip() for origin in cors_raw.split(",")
        ]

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

    @staticmethod
    def _obrigatoria(nome: str) -> str:
        """Retorna o valor da variavel ou levanta erro fatal."""
        valor = os.getenv(nome)
        if not valor:
            raise RuntimeError(
                f"{nome} nao configurada. Defina a variavel de ambiente."
            )
        return valor


# Instancia unica — importar de qualquer lugar com:
# from app.core.config import settings
settings = Settings()
