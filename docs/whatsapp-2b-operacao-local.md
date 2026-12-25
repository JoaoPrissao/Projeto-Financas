# WhatsApp 2b: operação local (corte, retorno e diagnóstico)

Escopo: ambiente local de desenvolvimento (Docker Compose). A operação real na Meta (conta, número,
endereço público) é a OPS-01 e não está aqui.

A 2b troca o processamento em memória da 2a por uma fila durável no PostgreSQL: a rota admite o
evento, faz commit e só então responde ACK; o worker (`whatsapp-worker`) processa e envia depois.
Backend e worker precisam ser da mesma versão e do mesmo schema.

## 1. Corte da 2a para a 2b

Ordem obrigatória. Pular passo deixa trabalho sem consumidor ou um worker sobre schema errado.

1. **Interromper o intake 2a.** Pare de entregar webhooks ao backend (túnel/ngrok desligado ou
   número da Meta sem callback). Espere as tarefas antigas em memória terminarem: com o backend 2a
   ainda no ar, observe o log até não haver mais processamento e só então pare o contêiner
   (`docker compose stop backend`). Tarefa em memória que sobrar na parada é perdida.
2. **Aplicar a migração `2a810b4de073`.** Quem roda é o dono do banco (papel com DDL), nunca o papel
   da aplicação: `docker compose run --rm backend alembic upgrade head`. Ela substitui as funções
   antigas do banco de desenvolvimento; antes dela o worker recusa subir (saída 2, abaixo).
3. **Subir backend e worker compatíveis, juntos, da mesma imagem:**

       docker compose --profile whatsapp-worker up -d --build backend whatsapp-worker

   O worker fica fora do `up` padrão por causa do perfil `whatsapp-worker`.
4. **Validar com fakes antes de retomar o intake.** Da raiz:

       docker compose exec -T backend pytest -q tests/test_whatsapp_webhook.py tests/test_whatsapp_processador.py tests/test_whatsapp_worker.py

   Os testes usam o banco `financas_test_db` e adapters falsos de WhatsApp e LLM: nada sai para a
   Meta. Confira também `docker compose ps` (worker `Up`, sem reinício em laço) e
   `docker compose logs whatsapp-worker`.
5. **Retomar o intake** (religar o callback). A Meta reentrega o que recebeu 503 durante o corte; a
   deduplicação por id de mensagem evita lançamento duplicado.

Observação: o `command` do compose local mantém `--reload` e `--no-access-log` no backend. O
`--no-access-log` é obrigatório: o token do challenge de verificação (GET) vai na query e não pode
aparecer em log de acesso.

## 2. Retorno à versão antiga (2a)

A 2a não enxerga a fila durável. Antes de voltar:

- **Conservar:** se o trabalho durável pode esperar, deixe as tabelas como estão e volte. Os itens
  ficam parados e serão retomados quando a 2b voltar. Eles têm prazo (`WHATSAPP_2B_PRAZO_SEGUNDOS`,
  24 h, a janela de texto livre da Meta): quando a 2b voltar, o que já passou do prazo é encerrado
  com a causa `prazo_processamento` (processamento) ou `janela_expirada` (envio), sem processar.
- **Drenar:** mantenha o worker 2b rodando com o intake interrompido até a fila esvaziar (inbox sem
  itens ativos e outbox sem envios pendentes), e só então pare. O worker trata SIGTERM/SIGINT
  drenando por até 20 s; parar com envio em curso gera o desfecho incerto da seção 5.
- Não rode `alembic downgrade` com a fila não vazia: ele apagaria o trabalho conservado.

## 3. Status da rota `POST /api/v1/whatsapp/webhook`

| Status | Quando | O que fazer |
| --- | --- | --- |
| 200 | Admitido e confirmado em commit; ou payload sem evento útil; ou JSON inválido já assinado | Nada. É o ACK. |
| 403 | Assinatura `X-Hub-Signature-256` ausente ou inválida | Conferir `WHATSAPP_APP_SECRET`. Nada foi gravado. |
| 413 | Corpo acima de `WHATSAPP_2B_MAX_CORPO_BYTES`, ou mais candidatos que `WHATSAPP_2B_MAX_CANDIDATOS` | Esperado para abuso; o limite é configurável. |
| 503 | `WHATSAPP_PHONE_NUMBER_ID` não configurado; falha no commit da admissão; ou evento barrado por limite retryable (teto de marcas do remetente ou saturação global) | A Meta tenta de novo. Em falha de commit nada foi admitido pela metade (rollback). Um lote repetido, já admitido, devolve 200. |

Nenhum LLM nem envio acontece antes do ACK.

## 4. Worker: códigos de saída e logs

`python -m app.whatsapp_worker`. O contêiner tem `restart: unless-stopped`: saída diferente de 0
reinicia, então olhe o log em vez de só o estado.

| Saída | Significado | Ação |
| --- | --- | --- |
| 0 | Encerramento limpo por sinal | Nenhuma. |
| 1 | Erro inesperado (`worker_erro_inesperado tipo=<Classe>`) | Ler o log e a classe. Quase não ocorre: falha de unidade de trabalho vira backoff e o laço continua. |
| 2 | Contrato incompatível (`worker_contrato_incompativel faltando=<itens>`) | Schema ou funções do banco desatualizados: aplicar a migração (seção 1, passo 2). |
| 3 | Banco indisponível (`worker_banco_indisponivel tipo=<Classe>`) | Subir/consertar o banco. |
| 4 | Emissor não configurado | Faltam as variáveis do WhatsApp do envio (token e número). Sem elas o worker não sobe: evita fila acumulando sem saída. |

Durante a operação, falha transitória aparece como `worker_indisponivel tipo=<Classe>` (aviso). A
espera entre tentativas do laço é fixa e exponencial (1, 2, 4... até 30 s) e **não** usa as variáveis
de backoff: `WHATSAPP_2B_BACKOFF_*` e `WHATSAPP_2B_ENVIO_BACKOFF_*` governam só o reagendamento de
cada item na fila (processamento e envio).

A limpeza periódica das marcas de deduplicação, feita pelo worker, usa `WHATSAPP_2B_RETENCAO_SEGUNDOS`
(idade), `WHATSAPP_2B_LIMPEZA_LIMITE` (linhas por rodada) e `WHATSAPP_2B_JANELA_SEGUNDOS`.

Os logs só levam nomes de classe, contagens e motivos fixos: nunca corpo de mensagem, telefone,
token, segredo ou resposta bruta da Meta.

## 5. Desfecho de envio incerto

Quando o envio não pode afirmar se a Meta recebeu a mensagem, o worker **não reenvia sozinho**
(reenviar poderia duplicar para o usuário). Ele deixa o envio no estado `incerta` (terminal) e registra o log
`envio_incerto` com uma causa:

- `emissor_excecao`: o emissor levantou exceção depois de possivelmente ter enviado (timeout, queda
  de conexão).
- `aceite_sem_id`: a Meta respondeu aceitando, mas sem o id da mensagem, então não há como
  confirmar a entrega.

Como tratar: o lançamento financeiro já foi gravado e não depende do envio. Se o usuário reclamar
que não recebeu a confirmação, é possível reenviar manualmente; não há automação para isso.
Outros motivos de envio com métrica própria: `envio_vinculo_invalido` (o vínculo do canal deixou de valer entre a decisão e o envio; o envio vai
para `descartada` de propósito) e `envio_lock_timeout` (não obteve o lock a tempo; é rejeição
temporária e volta para nova tentativa).

## 6. Variáveis e unidades

Definidas em `backend/app/core/config.py` (`WHATSAPP_2B_PADROES`), lidas do `.env`. Toda variável é
um inteiro positivo (exceto `WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS`, que aceita 0). Valor inválido
derruba a inicialização, e as relações abaixo são checadas na partida.

| Variável | Padrão | Unidade | Para quê |
| --- | --- | --- | --- |
| `WHATSAPP_2B_MAX_CORPO_BYTES` | 3.000.000 | bytes | Corpo máximo do POST |
| `WHATSAPP_2B_MAX_CANDIDATOS` | 100 | eventos | Máximo de mensagens candidatas por POST |
| `WHATSAPP_2B_JANELA_SEGUNDOS` | 60 | s | Janela do limite por remetente |
| `WHATSAPP_2B_COTA_POR_JANELA` | 10 | mensagens | Admissões por remetente na janela |
| `WHATSAPP_2B_ATIVOS_POR_REMETENTE` | 20 | itens | Itens ativos por remetente |
| `WHATSAPP_2B_MARCAS_POR_REMETENTE` | 1.000 | marcas | Marcas de deduplicação por remetente |
| `WHATSAPP_2B_ATIVOS_GLOBAIS` | 1.000 | itens | Itens ativos no total |
| `WHATSAPP_2B_MARCAS_GLOBAIS` | 100.000 | marcas | Marcas de deduplicação no total |
| `WHATSAPP_2B_IDADE_MAXIMA_SEGUNDOS` | 604.800 (7 d) | s | Idade máxima aceita para um evento |
| `WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS` | 60 | s | Tolerância para timestamp no futuro |
| `WHATSAPP_2B_LEASE_SEGUNDOS` | 60 | s | Lease de processamento do inbox (maior que a extração) |
| `WHATSAPP_2B_MAX_TENTATIVAS` | 5 | tentativas | Tentativas de processamento |
| `WHATSAPP_2B_PRAZO_SEGUNDOS` | 86.400 (24 h) | s | Prazo para responder (janela de texto da Meta) |
| `WHATSAPP_2B_TIMEOUT_EXTRACAO_SEGUNDOS` | 15 | s | Timeout da extração por LLM |
| `WHATSAPP_2B_BACKOFF_BASE_SEGUNDOS` | 2 | s | Base do backoff do processamento |
| `WHATSAPP_2B_BACKOFF_MAX_SEGUNDOS` | 300 | s | Teto do backoff do processamento |
| `WHATSAPP_2B_ENVIO_LEASE_SEGUNDOS` | 30 | s | Lease do envio (maior que prazo HTTP + espera de locks) |
| `WHATSAPP_2B_ENVIO_MAX_TENTATIVAS` | 5 | tentativas | Tentativas de envio |
| `WHATSAPP_2B_ENVIO_PRAZO_HTTP_SEGUNDOS` | 10 | s | Timeout da chamada HTTP à Meta |
| `WHATSAPP_2B_ENVIO_ESPERA_LOCKS_SEGUNDOS` | 5 | s | Espera máxima por locks no envio |
| `WHATSAPP_2B_ENVIO_BACKOFF_BASE_SEGUNDOS` | 2 | s | Base do backoff do envio |
| `WHATSAPP_2B_ENVIO_BACKOFF_MAX_SEGUNDOS` | 300 | s | Teto do backoff do envio |
| `WHATSAPP_2B_RETENCAO_SEGUNDOS` | 691.200 (8 d) | s | Retenção das marcas de deduplicação |
| `WHATSAPP_2B_LIMPEZA_LIMITE` | 500 | linhas | Linhas apagadas por rodada de limpeza |

Relações validadas na partida: ativos por remetente ≤ globais; marcas por remetente ≤ globais;
lease > timeout de extração; lease de envio > prazo HTTP + espera de locks; prazo ≤ 24 h; retenção
≥ 8 d e ≥ idade máxima + 24 h; backoff base ≤ teto (processamento e envio).

Valores fixos, não configuráveis: janela de texto livre da Meta (24 h) e retenção mínima (8 d).
