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
from urllib.parse import urlsplit

from dotenv import load_dotenv

# Carrega .env antes de tudo
load_dotenv()

# Contrato fixo (não configurável): janela de texto livre da Meta e retenção mínima.
JANELA_TEXTO_META_SEGUNDOS = 24 * 60 * 60
RETENCAO_MINIMA_SEGUNDOS = 8 * 24 * 60 * 60

# Política da fila durável: nome da variável -> default aprovado (plano 04-03).
WHATSAPP_2B_PADROES: dict[str, int] = {
    # Entrada (corpo/lote) e admissão
    "WHATSAPP_2B_MAX_CORPO_BYTES": 3_000_000,
    "WHATSAPP_2B_MAX_CANDIDATOS": 100,
    "WHATSAPP_2B_JANELA_SEGUNDOS": 60,
    "WHATSAPP_2B_COTA_POR_JANELA": 10,
    "WHATSAPP_2B_ATIVOS_POR_REMETENTE": 20,
    "WHATSAPP_2B_MARCAS_POR_REMETENTE": 1_000,
    "WHATSAPP_2B_ATIVOS_GLOBAIS": 1_000,
    "WHATSAPP_2B_MARCAS_GLOBAIS": 100_000,
    "WHATSAPP_2B_IDADE_MAXIMA_SEGUNDOS": 7 * 24 * 60 * 60,
    "WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS": 60,
    # Processamento do inbox
    "WHATSAPP_2B_LEASE_SEGUNDOS": 60,
    "WHATSAPP_2B_MAX_TENTATIVAS": 5,
    "WHATSAPP_2B_PRAZO_SEGUNDOS": 24 * 60 * 60,
    "WHATSAPP_2B_TIMEOUT_EXTRACAO_SEGUNDOS": 15,
    "WHATSAPP_2B_BACKOFF_BASE_SEGUNDOS": 2,
    "WHATSAPP_2B_BACKOFF_MAX_SEGUNDOS": 300,
    # Envio (outbox)
    "WHATSAPP_2B_ENVIO_LEASE_SEGUNDOS": 30,
    "WHATSAPP_2B_ENVIO_MAX_TENTATIVAS": 5,
    "WHATSAPP_2B_ENVIO_PRAZO_HTTP_SEGUNDOS": 10,
    "WHATSAPP_2B_ENVIO_ESPERA_LOCKS_SEGUNDOS": 5,
    "WHATSAPP_2B_ENVIO_BACKOFF_BASE_SEGUNDOS": 2,
    "WHATSAPP_2B_ENVIO_BACKOFF_MAX_SEGUNDOS": 300,
    # Retenção das marcas de deduplicação
    "WHATSAPP_2B_RETENCAO_SEGUNDOS": 8 * 24 * 60 * 60,
    "WHATSAPP_2B_LIMPEZA_LIMITE": 500,
}


def _origens_cors(bruto: str) -> list[str]:
    """Lista de origens `http(s)://host[:porta]`, sem caminho. Vazia é válida
    (o BFF do Next fala com o backend pelo servidor e não precisa de CORS)."""
    origens: list[str] = []
    for item in bruto.split(","):
        origem = item.strip()
        if not origem:
            continue
        partes = urlsplit(origem)
        valida = (
            partes.scheme in {"http", "https"}
            and bool(partes.hostname)
            and partes.path == ""
            and partes.query == ""
            and partes.fragment == ""
        )
        if not valida:
            raise RuntimeError(
                f"CORS_ORIGINS inválida: {origem!r}. Use http(s)://host[:porta], "
                "sem caminho e sem '*'."
            )
        origens.append(origem)
    return origens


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
        # Validada no startup: `*` com credenciais refletiria qualquer origem.
        self.CORS_ORIGINS: list[str] = _origens_cors(
            os.getenv("CORS_ORIGINS", "http://localhost:3000")
        )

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

        # ─── Fila durável do WhatsApp (fatia 2b) ──────
        # Defaults = contrato aprovado no plano 04-03. Os testes injetam
        # valores reduzidos pelas Politica* do worker, não por aqui.
        for nome, padrao in WHATSAPP_2B_PADROES.items():
            setattr(self, nome, self._inteiro(nome, padrao))
        self._validar_whatsapp_2b()

        # ─── Limites de autenticação ──────────────────
        # Em memória do processo (core/limitador.py). Plano 06-04, SEG-01.
        self.LIMITE_LOGIN_FALHAS: int = self._inteiro_minimo("LIMITE_LOGIN_FALHAS", 5)
        self.LIMITE_LOGIN_JANELA_SEGUNDOS: int = self._inteiro_minimo(
            "LIMITE_LOGIN_JANELA_SEGUNDOS", 900
        )
        self.LIMITE_SIGNUP_POR_IP: int = self._inteiro_minimo("LIMITE_SIGNUP_POR_IP", 10)
        self.LIMITE_SIGNUP_JANELA_SEGUNDOS: int = self._inteiro_minimo(
            "LIMITE_SIGNUP_JANELA_SEGUNDOS", 3600
        )

    @classmethod
    def _inteiro_minimo(cls, nome: str, padrao: int) -> int:
        valor = cls._inteiro(nome, padrao)
        if valor < 1:
            raise RuntimeError(f"{nome} deve ser >= 1.")
        return valor

    @staticmethod
    def _inteiro(nome: str, padrao: int) -> int:
        bruto = os.getenv(nome)
        if bruto is None or bruto == "":
            return padrao
        try:
            return int(bruto)
        except ValueError:
            raise RuntimeError(f"{nome} deve ser um inteiro.") from None

    def _validar_whatsapp_2b(self) -> None:
        """Fail-fast para combinações que quebrariam o contrato da fila."""

        def exigir(condicao: bool, mensagem: str) -> None:
            if not condicao:
                raise RuntimeError(f"Configuração WHATSAPP_2B inválida: {mensagem}")

        valor = self.__dict__
        for nome in WHATSAPP_2B_PADROES:
            minimo = 0 if nome == "WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS" else 1
            exigir(valor[nome] >= minimo, f"{nome} deve ser >= {minimo}.")
        exigir(
            valor["WHATSAPP_2B_ATIVOS_POR_REMETENTE"] <= valor["WHATSAPP_2B_ATIVOS_GLOBAIS"],
            "ATIVOS_POR_REMETENTE não pode exceder ATIVOS_GLOBAIS.",
        )
        exigir(
            valor["WHATSAPP_2B_MARCAS_POR_REMETENTE"] <= valor["WHATSAPP_2B_MARCAS_GLOBAIS"],
            "MARCAS_POR_REMETENTE não pode exceder MARCAS_GLOBAIS.",
        )
        exigir(
            valor["WHATSAPP_2B_LEASE_SEGUNDOS"] > valor["WHATSAPP_2B_TIMEOUT_EXTRACAO_SEGUNDOS"],
            "LEASE_SEGUNDOS deve exceder TIMEOUT_EXTRACAO_SEGUNDOS.",
        )
        exigir(
            valor["WHATSAPP_2B_ENVIO_LEASE_SEGUNDOS"]
            > valor["WHATSAPP_2B_ENVIO_PRAZO_HTTP_SEGUNDOS"]
            + valor["WHATSAPP_2B_ENVIO_ESPERA_LOCKS_SEGUNDOS"],
            "ENVIO_LEASE_SEGUNDOS deve exceder ENVIO_PRAZO_HTTP_SEGUNDOS + ENVIO_ESPERA_LOCKS_SEGUNDOS.",
        )
        exigir(
            valor["WHATSAPP_2B_PRAZO_SEGUNDOS"] <= JANELA_TEXTO_META_SEGUNDOS,
            "PRAZO_SEGUNDOS não pode passar da janela de texto de 24 h.",
        )
        exigir(
            valor["WHATSAPP_2B_RETENCAO_SEGUNDOS"] >= RETENCAO_MINIMA_SEGUNDOS,
            "RETENCAO_SEGUNDOS deve ser de pelo menos 8 dias.",
        )
        exigir(
            valor["WHATSAPP_2B_RETENCAO_SEGUNDOS"]
            >= valor["WHATSAPP_2B_IDADE_MAXIMA_SEGUNDOS"] + JANELA_TEXTO_META_SEGUNDOS,
            "RETENCAO_SEGUNDOS deve cobrir IDADE_MAXIMA_SEGUNDOS mais 24 h.",
        )
        exigir(
            valor["WHATSAPP_2B_BACKOFF_BASE_SEGUNDOS"] <= valor["WHATSAPP_2B_BACKOFF_MAX_SEGUNDOS"]
            and valor["WHATSAPP_2B_ENVIO_BACKOFF_BASE_SEGUNDOS"]
            <= valor["WHATSAPP_2B_ENVIO_BACKOFF_MAX_SEGUNDOS"],
            "BACKOFF_BASE não pode exceder BACKOFF_MAX.",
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
