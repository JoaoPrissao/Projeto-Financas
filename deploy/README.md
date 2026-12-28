# Deploy de produção (OPS-02)

Passo a passo para subir o Finanças num servidor com Docker. Ensaiado em 28/12/2026 num
computador, com `DOMINIO=localhost` e dados inventados: build, migração, subida, cadastro,
login, transação e saída. Falta o que só existe num servidor: domínio de verdade e
certificado do Let's Encrypt. Parado, o conjunto usa cerca de 220 MB de memória.

Todos os comandos rodam **da raiz do repositório**. Para encurtar, o resto do arquivo
escreve `PROD` no lugar de `docker compose -f deploy/docker-compose.prod.yml`.

## Como é montado

- `caddy` é o único serviço com portas publicadas (80, 443). Faz TLS automático (Let's
  Encrypt) e manda o cabeçalho HSTS.
- `/api/v1/*` vai para o `backend`; todo o resto vai para o `frontend` (Next). O
  `/docs` do Swagger **não** é roteado: cai no Next e dá 404.
- `db` (Postgres 16), `backend`, `frontend`, `migrar` e `whatsapp-worker` ficam só na
  rede interna `interna`. O backend confia no cabeçalho `X-Forwarded-For` apenas do
  Caddy (IP fixo `172.30.0.10`).
- `migrar` e `whatsapp-worker` só sobem por *profile* (`migrar` e `whatsapp`).

## 1. Pré-requisitos

- Servidor com Docker e Docker Compose v2 (`docker compose version`).
- Um domínio com o DNS (registro A/AAAA) apontando para o servidor.
- Portas 80 e 443 livres (TCP; 443 também em UDP) e liberadas no firewall.

## 2. Variáveis de ambiente

Crie `deploy/.env` (o arquivo é ignorado pelo Git) com o modelo abaixo e troque **todo
valor `TROCAR`**. Não existe `deploy/.env.example` versionado: este bloco é o modelo.

```env
# Domínio e e-mail do Let's Encrypt
DOMINIO=TROCAR
ACME_EMAIL=TROCAR

# Banco. APP_DB_PASSWORD deve ser igual à senha em DATABASE_URL.
POSTGRES_USER=financas
POSTGRES_PASSWORD=TROCAR
POSTGRES_DB=financas_db
APP_DB_PASSWORD=TROCAR
DATABASE_URL=postgresql+asyncpg://financas_app:TROCAR@db:5432/financas_db
DATABASE_URL_ADMIN=postgresql+asyncpg://financas:TROCAR@db:5432/financas_db

# Segurança (ver "Gerar a SECRET_KEY" abaixo)
SECRET_KEY=TROCAR
AMBIENTE=prod
CORS_ORIGINS=https://TROCAR

# Opcionais (extrator de LLM e WhatsApp; ver seção 7)
OPENAI_API_KEY=
WHATSAPP_APP_SECRET=
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_NUMERO_EXIBIDO=
```

Pontos de atenção:

- `DATABASE_URL` usa o usuário `financas_app` (sujeito ao RLS); `DATABASE_URL_ADMIN`
  usa o dono do banco (`POSTGRES_USER`) e só serve à migração. A senha do dono é
  `POSTGRES_PASSWORD`; a do `financas_app` é `APP_DB_PASSWORD`. O compose esvazia
  `DATABASE_URL_ADMIN`, `POSTGRES_PASSWORD` e `APP_DB_PASSWORD` no `backend` e no
  `whatsapp-worker`: só o `migrar` recebe a URL do dono do banco.
- Evite `@`, `:`, `/` e `#` nas senhas: elas entram dentro de uma URL. Prefira
  `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
- `AMBIENTE=prod` liga o HSTS no backend e desliga o canal simulado do WhatsApp. Sem
  ele o backend sobe em modo de desenvolvimento.
- `CORS_ORIGINS` aceita `https://dominio` (sem caminho e sem `*`).
- O script de `deploy/db-init/` só roda com o **volume do banco novo**. Se você mudar
  `APP_DB_PASSWORD` depois do primeiro `up`, o role já existe com a senha antiga.

### Gerar a SECRET_KEY

```sh
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

A mesma `SECRET_KEY` assina o JWT no backend e é repassada ao frontend como
`AUTH_SECRET_KEY`. Trocar a chave desloga todo mundo.

## 3. Conferir o compose

```sh
docker compose -f deploy/docker-compose.prod.yml config --quiet
```

Sem saída e código 0 significa que o arquivo e o `.env` foram lidos sem erro. Variável
faltando aparece como aviso.

## 4. Build e migração

```sh
docker compose -f deploy/docker-compose.prod.yml build
docker compose -f deploy/docker-compose.prod.yml --profile migrar run --rm migrar
```

A migração sobe o banco sozinha (o `migrar` depende do `db` saudável) e aplica o
`alembic upgrade head`.

## 5. Subir e conferir

```sh
docker compose -f deploy/docker-compose.prod.yml up -d
docker compose -f deploy/docker-compose.prod.yml ps
```

Depois de alguns segundos (o Caddy pede o certificado na primeira vez):

- `https://<dominio>/login` abre a tela de entrada.
- `curl -sI https://<dominio>/login` mostra `strict-transport-security`.
- `https://<dominio>/docs` dá **404**.
- A saúde do backend aparece no `ps` (`healthy`); o `/health` dele não é público.

Se o certificado não sair, veja `docker compose -f deploy/docker-compose.prod.yml logs caddy`:
quase sempre é DNS ainda não propagado ou porta 80/443 bloqueada.

## 6. Atualizar a versão

```sh
git pull
docker compose -f deploy/docker-compose.prod.yml build
docker compose -f deploy/docker-compose.prod.yml --profile migrar run --rm migrar
docker compose -f deploy/docker-compose.prod.yml up -d
```

## 7. WhatsApp (só depois da OPS-01)

Antes é preciso ter conta, número e app configurados na Meta (item OPS-01, do João).
Com isso em mãos:

1. Preencha `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_TOKEN`,
   `WHATSAPP_PHONE_NUMBER_ID` e, se quiser mostrar o número na tela,
   `WHATSAPP_NUMERO_EXIBIDO` (o frontend precisa ser reconstruído: o valor é embutido
   no build).
2. Suba o worker:
   `docker compose -f deploy/docker-compose.prod.yml --profile whatsapp up -d whatsapp-worker`
3. Na Meta, configure o webhook em `https://<dominio>/api/v1/whatsapp/webhook`, com o
   mesmo `WHATSAPP_VERIFY_TOKEN`.

## 8. Limites conhecidos

- **Um único worker** do backend: o limitador de login/cadastro é em memória. Subir
  mais workers multiplica os limites.
- **Sem backup automático do banco.** Os dados estão no volume `postgres_data`; faça
  `pg_dump` periódico (ex.: `docker compose -f deploy/docker-compose.prod.yml exec -T db pg_dump -U financas financas_db > backup.sql`)
  até haver rotina própria.
- O middleware do Next lê `AUTH_SECRET_KEY` **em execução**. Se o login entrar em laço
  de redirecionamento, esse é o primeiro lugar a olhar: o `frontend` deve receber a
  mesma `SECRET_KEY` do backend.
- O roteamento é provisório: só `/api/v1/*` vai ao backend e ele fica exposto
  publicamente nessa rota.
