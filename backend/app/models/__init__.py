"""
Registro central dos models. Importar aqui garante que o Alembic autogenerate
enxergue todas as tabelas via Base.metadata.
"""

from app.models.categoria import Categoria
from app.models.conta import Conta
from app.models.tenant import Tenant
from app.models.usuario import Usuario

__all__ = ["Tenant", "Usuario", "Conta", "Categoria"]
