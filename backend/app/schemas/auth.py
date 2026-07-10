"""
auth.py — Schemas Pydantic (v2) do fluxo de autenticação.

Contrato consumido pelo frontend. Login e signup trafegam JSON (mais
natural para o fetch do Next.js do que form-urlencoded do OAuth2 padrão).
"""

import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=8, max_length=128)
    nome: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UsuarioResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    nome: str
    papel: str
    tenant_id: uuid.UUID
