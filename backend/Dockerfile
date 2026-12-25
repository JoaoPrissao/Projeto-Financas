FROM python:3.12-slim

WORKDIR /app

# Dependências de sistema para asyncpg
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Sem --reload (o dev liga por `command` no compose) e sem log de acesso: a query
# string do desafio do webhook da Meta carrega o hub.verify_token.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
