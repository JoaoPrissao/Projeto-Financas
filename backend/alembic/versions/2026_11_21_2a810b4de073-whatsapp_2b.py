"""Fila durável do WhatsApp 2b e operações pré-tenant de privilégio mínimo."""

from alembic import op

revision = "2a810b4de073"
down_revision = "f7a3c9e1b2d5"
branch_labels = None
depends_on = None


def _funcao(nome, argumentos, definicao):
    op.execute(definicao)
    assinatura = f"public.{nome}({argumentos})"
    op.execute(f"REVOKE ALL ON FUNCTION {assinatura} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {assinatura} TO financas_app")


def upgrade() -> None:
    op.execute("""
        ALTER TABLE public.canais_whatsapp
            ADD COLUMN geracao uuid NOT NULL DEFAULT gen_random_uuid();

        CREATE TABLE public.whatsapp_remetentes (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            origem text NOT NULL CHECK (length(origem) BETWEEN 1 AND 64),
            telefone text NOT NULL CHECK (telefone ~ '^[0-9]{8,15}$'),
            ultima_ordem bigint NOT NULL DEFAULT 0 CHECK (ultima_ordem >= 0),
            inicio_janela timestamptz,
            ids_na_janela integer NOT NULL DEFAULT 0 CHECK (ids_na_janela >= 0),
            CHECK (inicio_janela IS NOT NULL OR ids_na_janela = 0),
            UNIQUE (origem, telefone)
        );

        ALTER TABLE public.mensagens_whatsapp_processadas ADD COLUMN remetente_id uuid
            REFERENCES public.whatsapp_remetentes(id);
        CREATE INDEX whatsapp_marcas_remetente
            ON public.mensagens_whatsapp_processadas (remetente_id)
            WHERE remetente_id IS NOT NULL;

        CREATE TABLE public.whatsapp_inbox (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            message_id text NOT NULL UNIQUE
                REFERENCES public.mensagens_whatsapp_processadas(message_id),
            remetente_id uuid NOT NULL REFERENCES public.whatsapp_remetentes(id),
            ordem bigint NOT NULL CHECK (ordem > 0),
            tipo text NOT NULL CHECK (length(tipo) BETWEEN 1 AND 64),
            texto text CHECK (length(texto) <= 4096),
            admitida_em timestamptz NOT NULL,
            enviada_em timestamptz NOT NULL,
            canal_id uuid,
            tenant_id uuid,
            conta_id uuid,
            geracao uuid,
            estado text NOT NULL DEFAULT 'pendente'
                CHECK (estado IN ('pendente', 'concluida', 'descartada', 'falha')),
            causa text CHECK (causa IN (
                'vinculo_invalido', 'prazo_processamento', 'tentativas_esgotadas',
                'extrator_configuracao', 'extrator_resposta_invalida'
            )),
            disponivel_em timestamptz NOT NULL,
            tentativa uuid,
            numero_tentativas integer NOT NULL DEFAULT 0 CHECK (numero_tentativas >= 0),
            lease_ate timestamptz,
            CHECK (num_nonnulls(canal_id, tenant_id, conta_id, geracao) IN (0, 4)),
            CHECK (lease_ate IS NULL OR (tentativa IS NOT NULL AND estado = 'pendente')),
            CHECK (estado = 'pendente' OR texto IS NULL),
            UNIQUE (remetente_id, ordem)
        );
        CREATE INDEX whatsapp_inbox_cabecas
            ON public.whatsapp_inbox (remetente_id, ordem) WHERE estado = 'pendente';
        CREATE INDEX whatsapp_inbox_prazos
            ON public.whatsapp_inbox (disponivel_em, lease_ate) WHERE estado = 'pendente';

        CREATE TABLE public.whatsapp_outbox (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            inbox_id uuid NOT NULL UNIQUE REFERENCES public.whatsapp_inbox(id),
            destino text NOT NULL CHECK (destino ~ '^[0-9]{8,15}$'),
            canal_id uuid,
            tenant_id uuid,
            conta_id uuid,
            geracao uuid,
            texto text,
            estado text NOT NULL DEFAULT 'pendente'
                CHECK (estado IN ('pendente', 'enviando', 'aceita', 'falha', 'incerta', 'descartada')),
            causa text CHECK (causa ~ '^[a-z0-9_]{1,64}$'),
            disponivel_em timestamptz NOT NULL DEFAULT clock_timestamp(),
            tentativa uuid,
            numero_tentativas integer NOT NULL DEFAULT 0 CHECK (numero_tentativas >= 0),
            inicio_tentativa timestamptz,
            lease_ate timestamptz,
            -- Borda exclusiva: min(timestamp da Meta, primeira admissão) + 24 h.
            janela_ate timestamptz NOT NULL,
            -- Prazo de revisão de uma tentativa incerta: início da tentativa + 24 h.
            revisar_ate timestamptz,
            id_externo text,
            CHECK (num_nonnulls(canal_id, tenant_id, conta_id, geracao) IN (0, 4)),
            CHECK ((estado = 'enviando') = (lease_ate IS NOT NULL)),
            CHECK (lease_ate IS NULL OR tentativa IS NOT NULL),
            CHECK ((estado = 'aceita') = (id_externo IS NOT NULL)),
            CHECK ((estado = 'incerta') = (revisar_ate IS NOT NULL)),
            CHECK (estado IN ('pendente', 'enviando') OR texto IS NULL)
        );
        CREATE INDEX whatsapp_outbox_prazos
            ON public.whatsapp_outbox (disponivel_em) WHERE estado = 'pendente';
        CREATE INDEX whatsapp_outbox_leases
            ON public.whatsapp_outbox (lease_ate) WHERE estado = 'enviando';

        REVOKE ALL ON public.whatsapp_remetentes, public.whatsapp_inbox, public.whatsapp_outbox
            FROM PUBLIC, financas_app;
        REVOKE SELECT, INSERT ON public.mensagens_whatsapp_processadas FROM financas_app;
    """)
    _criar_vinculos()
    _criar_admissao()
    _criar_processamento()
    _criar_envio()


def _criar_vinculos() -> None:
    # A guarda existe mesmo antes do primeiro vínculo. Chamadores que processam
    # lotes a adquirem em ordem de telefone antes de travar linhas do canal.
    _funcao("whatsapp_travar_telefone", "text", """
        CREATE FUNCTION public.whatsapp_travar_telefone(p_telefone text)
        RETURNS void LANGUAGE sql SET search_path = pg_catalog, pg_temp
        AS $fn$
            SELECT pg_advisory_xact_lock(hashtextextended(p_telefone, 260402))
        $fn$
    """)
    _funcao("whatsapp_travar_canal", "text", """
        CREATE FUNCTION public.whatsapp_travar_canal(p_telefone text)
        RETURNS TABLE (id uuid, tenant_id uuid, conta_padrao_id uuid, geracao uuid, ativo boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        BEGIN
            PERFORM public.whatsapp_travar_telefone(p_telefone);
            RETURN QUERY
                SELECT c.id, c.tenant_id, c.conta_padrao_id, c.geracao, c.ativo
                FROM public.canais_whatsapp c WHERE c.telefone = p_telefone
                FOR SHARE;
        END
        $fn$
    """)
    op.execute("""
        CREATE FUNCTION public.whatsapp_renovar_vinculo()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        BEGIN
            -- A linha do canal já está travada pelo UPDATE/DELETE. Não tomar
            -- a guarda aqui, pois cascatas podem chegar sem uma guarda prévia.
            IF TG_OP = 'UPDATE' THEN
                IF (OLD.tenant_id, OLD.conta_padrao_id, OLD.ativo, OLD.telefone) IS NOT DISTINCT FROM
                   (NEW.tenant_id, NEW.conta_padrao_id, NEW.ativo, NEW.telefone) THEN
                    NEW.geracao := OLD.geracao;
                    RETURN NEW;
                END IF;
                NEW.geracao := gen_random_uuid();
            END IF;

            DELETE FROM public.conversas_bot
            WHERE telefone = OLD.telefone AND tenant_id = OLD.tenant_id;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END
        $fn$;
        REVOKE ALL ON FUNCTION public.whatsapp_renovar_vinculo() FROM PUBLIC;
        CREATE TRIGGER whatsapp_renovar_vinculo
            BEFORE UPDATE OR DELETE ON public.canais_whatsapp
            FOR EACH ROW EXECUTE FUNCTION public.whatsapp_renovar_vinculo();

        ALTER FUNCTION public.whatsapp_consumir_codigo(text, text)
            RENAME TO whatsapp_consumir_codigo_2a;
        REVOKE ALL ON FUNCTION public.whatsapp_consumir_codigo_2a(text, text) FROM financas_app;
    """)
    _funcao("whatsapp_consumir_codigo", "text, text", """
        CREATE FUNCTION public.whatsapp_consumir_codigo(p_codigo text, p_telefone text)
        RETURNS TABLE (tenant_id uuid)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_codigo public.codigos_pareamento%ROWTYPE;
            v_agora timestamptz;
        BEGIN
            PERFORM public.whatsapp_travar_telefone(p_telefone);
            PERFORM c.id FROM public.canais_whatsapp c
            WHERE c.telefone = p_telefone FOR UPDATE;

            SELECT c.* INTO v_codigo
            FROM public.codigos_pareamento c
            WHERE c.codigo = p_codigo AND c.usado_em IS NULL AND c.expira_em > clock_timestamp()
            ORDER BY c.created_at DESC, c.id
            LIMIT 1 FOR UPDATE;
            IF NOT FOUND THEN RETURN; END IF;

            v_agora := clock_timestamp();
            IF v_codigo.expira_em <= v_agora THEN RETURN; END IF;
            UPDATE public.codigos_pareamento
            SET usado_em = v_agora, updated_at = v_agora
            WHERE id = v_codigo.id;

            INSERT INTO public.canais_whatsapp (tenant_id, conta_padrao_id, telefone, ativo)
            VALUES (v_codigo.tenant_id, v_codigo.conta_padrao_id, p_telefone, true)
            ON CONFLICT (telefone) DO UPDATE
            SET tenant_id = EXCLUDED.tenant_id, conta_padrao_id = EXCLUDED.conta_padrao_id,
                ativo = true, updated_at = clock_timestamp();

            RETURN QUERY SELECT v_codigo.tenant_id;
        END
        $fn$
    """)


def _criar_admissao() -> None:
    _funcao("whatsapp_admitir", "jsonb, timestamptz, jsonb", """
        CREATE FUNCTION public.whatsapp_admitir(
            p_eventos jsonb, p_agora timestamptz, p_politica jsonb
        )
        RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_janela interval := make_interval(secs => (p_politica->>'janela_segundos')::integer);
            v_cota integer := (p_politica->>'cota_por_janela')::integer;
            v_ativos_remetente integer := (p_politica->>'ativos_por_remetente')::integer;
            v_marcas_remetente integer := (p_politica->>'marcas_por_remetente')::integer;
            v_ativos_globais integer := (p_politica->>'ativos_globais')::integer;
            v_marcas_globais integer := (p_politica->>'marcas_globais')::integer;
            v_idade_maxima interval := make_interval(
                secs => (p_politica->>'idade_maxima_segundos')::integer
            );
            v_adiantamento interval := make_interval(
                secs => (p_politica->>'adiantamento_segundos')::integer
            );
            v_evento jsonb;
            v_telefone text;
            v_telefones text[] := ARRAY[]::text[];
            v_remetente public.whatsapp_remetentes%ROWTYPE;
            v_ordem bigint;
            v_canal public.canais_whatsapp%ROWTYPE;
            v_recebida timestamptz;
            v_agora timestamptz;
            v_enviada_em timestamptz;
            v_total_marcas bigint;
            v_total_ativos bigint;
            v_total_local bigint;
            v_reentrega boolean := false;
        BEGIN
            IF jsonb_array_length(p_eventos) = 0 THEN RETURN false; END IF;

            v_recebida := coalesce(p_agora, clock_timestamp());

            FOR v_telefone IN
                SELECT DISTINCT e->>'telefone' AS telefone
                FROM jsonb_array_elements(p_eventos) AS lote(e)
                WHERE (e->>'enviada_em')::timestamptz
                          BETWEEN v_recebida - v_idade_maxima AND v_recebida + v_adiantamento
                  AND NOT EXISTS (
                      SELECT 1 FROM public.mensagens_whatsapp_processadas m
                      WHERE m.message_id = e->>'message_id'
                  )
                ORDER BY telefone
            LOOP
                PERFORM public.whatsapp_travar_telefone(v_telefone);
                v_telefones := array_append(v_telefones, v_telefone);
            END LOOP;

            IF cardinality(v_telefones) = 0 THEN RETURN false; END IF;

            PERFORM c.id
            FROM public.canais_whatsapp c
            WHERE c.telefone = ANY(v_telefones)
            ORDER BY c.telefone
            FOR SHARE OF c;

            INSERT INTO public.whatsapp_remetentes (origem, telefone)
            SELECT DISTINCT e->>'origem', e->>'telefone'
            FROM jsonb_array_elements(p_eventos) AS lote(e)
            WHERE e->>'telefone' = ANY(v_telefones)
              AND (e->>'enviada_em')::timestamptz
                      BETWEEN v_recebida - v_idade_maxima AND v_recebida + v_adiantamento
              AND NOT EXISTS (
                  SELECT 1 FROM public.mensagens_whatsapp_processadas m
                  WHERE m.message_id = e->>'message_id'
              )
            ORDER BY 2, 1
            ON CONFLICT (origem, telefone) DO NOTHING;

            PERFORM r.id
            FROM public.whatsapp_remetentes r
            JOIN (
                SELECT DISTINCT e->>'origem' AS origem, e->>'telefone' AS telefone
                FROM jsonb_array_elements(p_eventos) AS lote(e)
            ) l USING (origem, telefone)
            WHERE r.telefone = ANY(v_telefones)
            ORDER BY r.telefone, r.origem
            FOR UPDATE OF r;

            -- Só serializa o orçamento global depois de obter as guardas do lote.
            PERFORM pg_advisory_xact_lock(47621, 1);
            v_agora := coalesce(p_agora, clock_timestamp());
            FOR v_evento IN SELECT e FROM jsonb_array_elements(p_eventos) AS lote(e)
            LOOP
                IF EXISTS (
                    SELECT 1 FROM public.mensagens_whatsapp_processadas m
                    WHERE m.message_id = v_evento->>'message_id'
                ) THEN CONTINUE; END IF;

                v_enviada_em := (v_evento->>'enviada_em')::timestamptz;
                IF v_enviada_em NOT BETWEEN v_agora - v_idade_maxima
                    AND v_recebida + v_adiantamento THEN CONTINUE; END IF;
                IF NOT (v_evento->>'telefone' = ANY(v_telefones)) THEN
                    v_reentrega := true;
                    CONTINUE;
                END IF;

                SELECT r.* INTO STRICT v_remetente
                FROM public.whatsapp_remetentes r
                WHERE (r.origem, r.telefone) = (v_evento->>'origem', v_evento->>'telefone');

                SELECT count(*) INTO v_total_local
                FROM public.mensagens_whatsapp_processadas m
                WHERE m.remetente_id = v_remetente.id;
                IF v_total_local >= v_marcas_remetente THEN
                    v_reentrega := true;
                    CONTINUE;
                END IF;

                IF v_total_marcas IS NULL THEN
                    SELECT count(*) INTO v_total_marcas
                    FROM public.mensagens_whatsapp_processadas;
                END IF;

                INSERT INTO public.mensagens_whatsapp_processadas (message_id, recebida_em, remetente_id)
                VALUES (v_evento->>'message_id', v_agora, v_remetente.id)
                ON CONFLICT (message_id) DO NOTHING;
                IF NOT FOUND THEN CONTINUE; END IF;

                v_total_marcas := v_total_marcas + 1;
                IF v_total_marcas > v_marcas_globais THEN
                    RAISE EXCEPTION 'Capacidade global de marcas do WhatsApp atingida'
                        USING ERRCODE = 'P0001';
                END IF;

                IF v_remetente.inicio_janela IS NULL OR v_agora >= v_remetente.inicio_janela + v_janela THEN
                    v_remetente.inicio_janela := v_agora;
                    v_remetente.ids_na_janela := 0;
                END IF;
                IF v_remetente.ids_na_janela >= v_cota THEN CONTINUE; END IF;

                UPDATE public.whatsapp_remetentes
                SET inicio_janela = v_remetente.inicio_janela,
                    ids_na_janela = v_remetente.ids_na_janela + 1
                WHERE id = v_remetente.id;

                SELECT
                    (SELECT count(*) FROM public.whatsapp_inbox i
                     WHERE i.remetente_id = v_remetente.id AND i.estado = 'pendente')
                    +
                    (SELECT count(*) FROM public.whatsapp_outbox o
                     JOIN public.whatsapp_inbox i ON i.id = o.inbox_id
                     WHERE i.remetente_id = v_remetente.id AND o.estado IN ('pendente', 'enviando'))
                INTO v_total_local;
                IF v_total_local >= v_ativos_remetente THEN CONTINUE; END IF;

                IF v_total_ativos IS NULL THEN
                    SELECT
                        (SELECT count(*) FROM public.whatsapp_inbox WHERE estado = 'pendente')
                        +
                        (SELECT count(*) FROM public.whatsapp_outbox WHERE estado IN ('pendente', 'enviando'))
                    INTO v_total_ativos;
                END IF;
                IF v_total_ativos >= v_ativos_globais THEN
                    RAISE EXCEPTION 'Capacidade global de trabalho do WhatsApp atingida'
                        USING ERRCODE = 'P0001';
                END IF;

                UPDATE public.whatsapp_remetentes r
                SET ultima_ordem = ultima_ordem + 1
                WHERE r.id = v_remetente.id
                RETURNING r.ultima_ordem INTO v_ordem;

                SELECT c.* INTO v_canal
                FROM public.canais_whatsapp c
                WHERE c.telefone = v_evento->>'telefone' AND c.ativo;

                INSERT INTO public.whatsapp_inbox (
                    message_id, remetente_id, ordem, tipo, texto, admitida_em, enviada_em,
                    canal_id, tenant_id, conta_id, geracao, disponivel_em
                ) VALUES (
                    v_evento->>'message_id', v_remetente.id, v_ordem, v_evento->>'tipo',
                    v_evento->>'texto', v_agora, v_enviada_em,
                    v_canal.id, v_canal.tenant_id, v_canal.conta_padrao_id, v_canal.geracao, v_agora
                );
                v_total_ativos := v_total_ativos + 1;
            END LOOP;
            RETURN v_reentrega;
        END
        $fn$
    """)


def _criar_processamento() -> None:
    _funcao("whatsapp_claim_inbox", "timestamptz, integer, integer", """
        CREATE FUNCTION public.whatsapp_claim_inbox(
            p_agora timestamptz, p_lease integer, p_max_tentativas integer DEFAULT 5
        )
        RETURNS TABLE (id uuid, tentativa uuid, numero_tentativas integer, esgotada boolean)
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
            WITH tempo AS MATERIALIZED (
                SELECT coalesce(p_agora, clock_timestamp()) AS agora
            ), candidata AS (
                SELECT i.id, i.numero_tentativas
                FROM public.whatsapp_inbox i CROSS JOIN tempo
                WHERE i.estado = 'pendente' AND i.disponivel_em <= tempo.agora
                  AND (i.lease_ate IS NULL OR i.lease_ate <= tempo.agora)
                  AND NOT EXISTS (
                    SELECT 1 FROM public.whatsapp_inbox anterior
                    WHERE anterior.remetente_id = i.remetente_id
                      AND anterior.estado = 'pendente' AND anterior.ordem < i.ordem
                  )
                ORDER BY i.disponivel_em, i.admitida_em, i.id
                LIMIT 1 FOR UPDATE OF i SKIP LOCKED
            )
            UPDATE public.whatsapp_inbox i
            SET tentativa = gen_random_uuid(),
                numero_tentativas = i.numero_tentativas + (i.numero_tentativas < p_max_tentativas)::integer,
                lease_ate = tempo.agora + make_interval(secs => p_lease)
            FROM candidata, tempo
            WHERE i.id = candidata.id
            RETURNING i.id, i.tentativa, i.numero_tentativas,
                candidata.numero_tentativas >= p_max_tentativas
        $fn$
    """)
    _funcao("whatsapp_validar_inbox", "uuid, uuid, timestamptz", """
        CREATE FUNCTION public.whatsapp_validar_inbox(
            p_id uuid, p_tentativa uuid, p_agora timestamptz
        )
        RETURNS TABLE (
            telefone text, tipo text, texto text, canal_id uuid, tenant_id uuid, conta_id uuid, geracao uuid,
            admitida_em timestamptz, enviada_em timestamptz, vinculo_valido boolean
        )
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_entrada public.whatsapp_inbox%ROWTYPE;
            v_telefone text;
            v_canal record;
        BEGIN
            SELECT r.telefone INTO v_telefone
            FROM public.whatsapp_remetentes r
            JOIN public.whatsapp_inbox i ON i.remetente_id = r.id
            WHERE i.id = p_id;
            IF NOT FOUND THEN RETURN; END IF;

            SELECT c.* INTO v_canal FROM public.whatsapp_travar_canal(v_telefone) c;

            PERFORM r.id
            FROM public.whatsapp_remetentes r
            JOIN public.whatsapp_inbox i ON i.remetente_id = r.id
            WHERE i.id = p_id
            FOR UPDATE OF r;

            SELECT i.* INTO v_entrada
            FROM public.whatsapp_inbox i
            WHERE i.id = p_id AND i.tentativa = p_tentativa AND i.estado = 'pendente'
            FOR UPDATE;
            IF NOT FOUND OR v_entrada.lease_ate IS NULL THEN RETURN; END IF;

            IF v_entrada.lease_ate <= coalesce(p_agora, clock_timestamp()) OR EXISTS (
                SELECT 1 FROM public.whatsapp_inbox i
                WHERE i.remetente_id = v_entrada.remetente_id
                  AND i.estado = 'pendente' AND i.ordem < v_entrada.ordem
            ) THEN RETURN; END IF;

            RETURN QUERY SELECT v_telefone, v_entrada.tipo, v_entrada.texto,
                v_entrada.canal_id, v_entrada.tenant_id, v_entrada.conta_id, v_entrada.geracao,
                v_entrada.admitida_em, v_entrada.enviada_em,
                CASE WHEN v_entrada.canal_id IS NULL THEN NOT coalesce(v_canal.ativo, false)
                ELSE coalesce(v_canal.ativo AND
                    (v_canal.id, v_canal.tenant_id, v_canal.conta_padrao_id, v_canal.geracao) =
                    (v_entrada.canal_id, v_entrada.tenant_id, v_entrada.conta_id, v_entrada.geracao),
                    false) END;
        END
        $fn$
    """)
    _funcao("whatsapp_finalizar_inbox", "uuid, uuid, text, timestamptz, text, boolean", """
        CREATE FUNCTION public.whatsapp_finalizar_inbox(
            p_id uuid, p_tentativa uuid, p_resposta text, p_agora timestamptz,
            p_causa text, p_pareou boolean
        )
        RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_entrada public.whatsapp_inbox%ROWTYPE;
            v_destino text;
            v_canal record;
        BEGIN
            SELECT r.telefone INTO v_destino
            FROM public.whatsapp_remetentes r
            JOIN public.whatsapp_inbox i ON i.remetente_id = r.id WHERE i.id = p_id;
            IF NOT FOUND THEN RETURN false; END IF;

            IF p_pareou THEN
                SELECT c.* INTO v_canal FROM public.whatsapp_travar_canal(v_destino) c;
                IF NOT FOUND OR NOT v_canal.ativo THEN RETURN false; END IF;
            END IF;

            UPDATE public.whatsapp_inbox i
            SET estado = CASE
                    WHEN p_resposta IS NOT NULL THEN 'concluida'
                    WHEN p_causa = 'vinculo_invalido' THEN 'descartada'
                    ELSE 'falha'
                END,
                causa = p_causa, texto = NULL, lease_ate = NULL
            WHERE i.id = p_id AND i.tentativa = p_tentativa AND i.estado = 'pendente'
              AND i.lease_ate > coalesce(p_agora, clock_timestamp())
              AND (NOT p_pareou OR i.canal_id IS NULL)
            RETURNING i.* INTO v_entrada;
            IF NOT FOUND THEN RETURN false; END IF;

            IF p_resposta IS NOT NULL THEN
                IF p_pareou THEN
                    v_entrada.canal_id := v_canal.id;
                    v_entrada.tenant_id := v_canal.tenant_id;
                    v_entrada.conta_id := v_canal.conta_padrao_id;
                    v_entrada.geracao := v_canal.geracao;
                END IF;
                INSERT INTO public.whatsapp_outbox (
                    inbox_id, destino, canal_id, tenant_id, conta_id, geracao, texto, janela_ate
                ) VALUES (
                    p_id, v_destino, v_entrada.canal_id, v_entrada.tenant_id,
                    v_entrada.conta_id, v_entrada.geracao, p_resposta,
                    least(v_entrada.enviada_em, v_entrada.admitida_em) + interval '24 hours'
                );
            END IF;
            RETURN true;
        END
        $fn$
    """)
    _funcao("whatsapp_concluir_inbox", "uuid, uuid, text, timestamptz", """
        CREATE FUNCTION public.whatsapp_concluir_inbox(
            p_id uuid, p_tentativa uuid, p_resposta text, p_agora timestamptz
        )
        RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
            SELECT public.whatsapp_finalizar_inbox(
                p_id, p_tentativa, p_resposta, p_agora,
                CASE WHEN p_resposta IS NULL THEN 'vinculo_invalido' END, false
            )
        $fn$
    """)
    _funcao("whatsapp_reagendar_inbox", "uuid, uuid, timestamptz, timestamptz", """
        CREATE FUNCTION public.whatsapp_reagendar_inbox(
            p_id uuid, p_tentativa uuid, p_agora timestamptz, p_disponivel timestamptz
        )
        RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM public.whatsapp_validar_inbox(p_id, p_tentativa, p_agora) v
                WHERE v.vinculo_valido
            ) THEN RETURN false; END IF;

            UPDATE public.whatsapp_inbox i
            SET disponivel_em = p_disponivel, lease_ate = NULL
            WHERE i.id = p_id AND i.tentativa = p_tentativa AND i.estado = 'pendente'
              AND i.lease_ate > coalesce(p_agora, clock_timestamp());
            RETURN FOUND;
        END
        $fn$
    """)
    _funcao("whatsapp_inbox_concluida", "uuid, uuid", """
        CREATE FUNCTION public.whatsapp_inbox_concluida(p_id uuid, p_tentativa uuid)
        RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
            SELECT EXISTS (
                SELECT 1 FROM public.whatsapp_inbox i
                WHERE i.id = p_id AND i.tentativa = p_tentativa AND i.estado <> 'pendente'
            )
        $fn$
    """)


def _criar_envio() -> None:
    # Só a cabeça não terminal de cada remetente é elegível: uma resposta em
    # backoff segura as seguintes do mesmo remetente e não bloqueia os outros.
    _funcao("whatsapp_iniciar_envio", "integer, integer, timestamptz", """
        CREATE FUNCTION public.whatsapp_iniciar_envio(
            p_lease integer, p_max_tentativas integer DEFAULT 5, p_agora timestamptz DEFAULT NULL
        )
        RETURNS TABLE (
            id uuid, tentativa uuid, numero_tentativas integer,
            janela_ate timestamptz, lease_ate timestamptz
        )
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
            WITH tempo AS MATERIALIZED (
                SELECT coalesce(p_agora, clock_timestamp()) AS agora
            ), candidata AS (
                SELECT o.id FROM public.whatsapp_outbox o
                JOIN public.whatsapp_inbox i ON i.id = o.inbox_id
                CROSS JOIN tempo
                WHERE o.estado = 'pendente' AND o.disponivel_em <= tempo.agora
                  AND o.janela_ate > tempo.agora AND o.numero_tentativas < p_max_tentativas
                  AND NOT EXISTS (
                    SELECT 1 FROM public.whatsapp_outbox anterior
                    JOIN public.whatsapp_inbox ia ON ia.id = anterior.inbox_id
                    WHERE ia.remetente_id = i.remetente_id AND ia.ordem < i.ordem
                      AND anterior.estado IN ('pendente', 'enviando')
                  )
                ORDER BY o.disponivel_em, o.id
                LIMIT 1 FOR UPDATE OF o SKIP LOCKED
            )
            UPDATE public.whatsapp_outbox o SET
                estado = 'enviando', tentativa = gen_random_uuid(),
                numero_tentativas = o.numero_tentativas + 1,
                inicio_tentativa = tempo.agora,
                lease_ate = tempo.agora + make_interval(secs => p_lease)
            FROM candidata, tempo WHERE o.id = candidata.id
            RETURNING o.id, o.tentativa, o.numero_tentativas, o.janela_ate, o.lease_ate
        $fn$
    """)
    # Mantém a guarda por telefone e a trava compartilhada do canal até o fim
    # da transação do chamador, que faz o POST. A linha da outbox não é travada.
    _funcao("whatsapp_validar_envio", "uuid, uuid, timestamptz", """
        CREATE FUNCTION public.whatsapp_validar_envio(
            p_id uuid, p_tentativa uuid, p_agora timestamptz DEFAULT NULL
        )
        RETURNS TABLE (
            destino text, texto text, origem text, vinculo_valido boolean,
            lease_ate timestamptz, janela_ate timestamptz, agora timestamptz
        )
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_destino text;
            v_origem text;
            v_canal record;
            v_envio public.whatsapp_outbox%ROWTYPE;
        BEGIN
            SELECT o.destino, r.origem INTO v_destino, v_origem
            FROM public.whatsapp_outbox o
            JOIN public.whatsapp_inbox i ON i.id = o.inbox_id
            JOIN public.whatsapp_remetentes r ON r.id = i.remetente_id
            WHERE o.id = p_id;
            IF NOT FOUND THEN RETURN; END IF;

            SELECT c.* INTO v_canal FROM public.whatsapp_travar_canal(v_destino) c;

            SELECT o.* INTO v_envio FROM public.whatsapp_outbox o
            WHERE o.id = p_id AND o.tentativa = p_tentativa AND o.estado = 'enviando';
            IF NOT FOUND THEN RETURN; END IF;

            RETURN QUERY SELECT v_envio.destino, v_envio.texto, v_origem,
                CASE WHEN v_envio.canal_id IS NULL THEN NOT coalesce(v_canal.ativo, false)
                ELSE coalesce(v_canal.ativo AND
                    (v_canal.id, v_canal.tenant_id, v_canal.conta_padrao_id, v_canal.geracao) =
                    (v_envio.canal_id, v_envio.tenant_id, v_envio.conta_id, v_envio.geracao),
                    false) END,
                v_envio.lease_ate, v_envio.janela_ate, coalesce(p_agora, clock_timestamp());
        END
        $fn$
    """)
    # Resultados que não são aceitação: reagenda só a outbox, ou encerra e limpa o texto.
    _funcao("whatsapp_resolver_envio", "uuid, uuid, text, text, timestamptz, integer, timestamptz", """
        CREATE FUNCTION public.whatsapp_resolver_envio(
            p_id uuid, p_tentativa uuid, p_resultado text, p_causa text,
            p_proxima timestamptz, p_max_tentativas integer, p_agora timestamptz DEFAULT NULL
        )
        RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_envio public.whatsapp_outbox%ROWTYPE;
            v_agora timestamptz := coalesce(p_agora, clock_timestamp());
            v_estado text;
            v_causa text := p_causa;
        BEGIN
            SELECT o.* INTO v_envio FROM public.whatsapp_outbox o
            WHERE o.id = p_id AND o.tentativa = p_tentativa AND o.estado = 'enviando'
            FOR UPDATE;
            IF NOT FOUND THEN RETURN NULL; END IF;

            IF p_resultado = 'rejeicao_temporaria' THEN
                IF v_envio.numero_tentativas >= p_max_tentativas THEN
                    v_estado := 'falha'; v_causa := 'tentativas_esgotadas';
                ELSIF v_agora >= v_envio.janela_ate OR p_proxima >= v_envio.janela_ate THEN
                    v_estado := 'falha'; v_causa := 'janela_expirada';
                ELSE
                    v_estado := 'pendente';
                END IF;
            ELSIF p_resultado = 'permanente' THEN
                v_estado := 'falha';
            ELSIF p_resultado = 'incerto' THEN
                v_estado := 'incerta';
            ELSIF p_resultado = 'vinculo_invalido' THEN
                v_estado := 'descartada'; v_causa := 'vinculo_invalido';
            ELSE
                RAISE EXCEPTION 'Resultado de envio desconhecido' USING ERRCODE = '22023';
            END IF;

            UPDATE public.whatsapp_outbox o SET
                estado = v_estado, causa = v_causa, lease_ate = NULL,
                disponivel_em = CASE WHEN v_estado = 'pendente' THEN p_proxima ELSE o.disponivel_em END,
                texto = CASE WHEN v_estado = 'pendente' THEN o.texto END,
                revisar_ate = CASE WHEN v_estado = 'incerta'
                    THEN o.inicio_tentativa + interval '24 hours' END
            WHERE o.id = p_id;
            RETURN v_estado;
        END
        $fn$
    """)
    # Tentativa abandonada vira incerta e janela vencida vira falha, sempre sob
    # a guarda do telefone, em ordem de telefone como a admissão.
    _funcao("whatsapp_recuperar_envios", "timestamptz, integer", """
        CREATE FUNCTION public.whatsapp_recuperar_envios(
            p_agora timestamptz DEFAULT NULL, p_limite integer DEFAULT 100
        )
        RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_agora timestamptz := coalesce(p_agora, clock_timestamp());
            v_envio record;
            v_total integer := 0;
            v_linhas integer;
        BEGIN
            FOR v_envio IN
                SELECT o.id, o.destino FROM public.whatsapp_outbox o
                WHERE (o.estado = 'enviando' AND o.lease_ate <= v_agora)
                   OR (o.estado = 'pendente' AND o.janela_ate <= v_agora)
                ORDER BY o.destino, o.id LIMIT p_limite
            LOOP
                PERFORM public.whatsapp_travar_telefone(v_envio.destino);
                UPDATE public.whatsapp_outbox o SET
                    estado = CASE WHEN o.estado = 'enviando' THEN 'incerta' ELSE 'falha' END,
                    causa = CASE WHEN o.estado = 'enviando' THEN 'tentativa_abandonada'
                                 ELSE 'janela_expirada' END,
                    revisar_ate = CASE WHEN o.estado = 'enviando'
                        THEN o.inicio_tentativa + interval '24 hours' END,
                    lease_ate = NULL, texto = NULL
                WHERE o.id = v_envio.id
                  AND ((o.estado = 'enviando' AND o.lease_ate <= v_agora)
                    OR (o.estado = 'pendente' AND o.janela_ate <= v_agora));
                GET DIAGNOSTICS v_linhas = ROW_COUNT;
                v_total := v_total + v_linhas;
            END LOOP;
            RETURN v_total;
        END
        $fn$
    """)
    # Apaga marcas com idade completa e sem trabalho ativo, com no máximo
    # p_limite por chamada, sob a guarda do remetente. Libera só a capacidade
    # do remetente de cada marca; a marca legada não tem remetente.
    _funcao("whatsapp_limpar_marcas", "timestamptz, integer, integer, integer", """
        CREATE FUNCTION public.whatsapp_limpar_marcas(
            p_agora timestamptz DEFAULT NULL, p_idade_segundos integer DEFAULT 691200,
            p_limite integer DEFAULT 500, p_janela_segundos integer DEFAULT 60
        )
        RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
        DECLARE
            v_agora timestamptz := coalesce(p_agora, clock_timestamp());
            v_limite_idade timestamptz := v_agora - make_interval(secs => p_idade_segundos);
            v_marca record;
            v_total integer := 0;
            v_linhas integer;
        BEGIN
            FOR v_marca IN
                SELECT m.message_id, m.remetente_id, r.telefone
                FROM public.mensagens_whatsapp_processadas m
                LEFT JOIN public.whatsapp_remetentes r ON r.id = m.remetente_id
                WHERE m.recebida_em <= v_limite_idade
                  AND NOT EXISTS (
                      SELECT 1 FROM public.whatsapp_inbox i
                      LEFT JOIN public.whatsapp_outbox o ON o.inbox_id = i.id
                      WHERE i.message_id = m.message_id
                        AND (i.estado = 'pendente' OR o.estado IN ('pendente', 'enviando'))
                  )
                ORDER BY r.telefone NULLS FIRST, m.message_id LIMIT p_limite
            LOOP
                IF v_marca.telefone IS NOT NULL THEN
                    PERFORM public.whatsapp_travar_telefone(v_marca.telefone);
                END IF;
                IF EXISTS (
                    SELECT 1 FROM public.whatsapp_inbox i
                    LEFT JOIN public.whatsapp_outbox o ON o.inbox_id = i.id
                    WHERE i.message_id = v_marca.message_id
                      AND (i.estado = 'pendente' OR o.estado IN ('pendente', 'enviando'))
                ) THEN CONTINUE; END IF;

                DELETE FROM public.whatsapp_outbox o USING public.whatsapp_inbox i
                WHERE o.inbox_id = i.id AND i.message_id = v_marca.message_id;
                DELETE FROM public.whatsapp_inbox WHERE message_id = v_marca.message_id;
                DELETE FROM public.mensagens_whatsapp_processadas m
                WHERE m.message_id = v_marca.message_id AND m.recebida_em <= v_limite_idade;
                GET DIAGNOSTICS v_linhas = ROW_COUNT;
                v_total := v_total + v_linhas;

                -- O estado do remetente só vence com a janela encerrada e sem marcas.
                IF v_linhas > 0 AND v_marca.remetente_id IS NOT NULL THEN
                    DELETE FROM public.whatsapp_remetentes r
                    WHERE r.id = v_marca.remetente_id
                      AND (r.inicio_janela IS NULL
                           OR r.inicio_janela + make_interval(secs => p_janela_segundos) <= v_agora)
                      AND NOT EXISTS (SELECT 1 FROM public.mensagens_whatsapp_processadas m
                                      WHERE m.remetente_id = r.id)
                      AND NOT EXISTS (SELECT 1 FROM public.whatsapp_inbox i
                                      WHERE i.remetente_id = r.id);
                END IF;
            END LOOP;
            RETURN v_total;
        END
        $fn$
    """)
    _funcao("whatsapp_aceitar_envio", "uuid, uuid, text", """
        CREATE FUNCTION public.whatsapp_aceitar_envio(
            p_id uuid, p_tentativa uuid, p_id_externo text
        )
        RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
            WITH aceita AS (
                UPDATE public.whatsapp_outbox o
                SET estado = 'aceita', lease_ate = NULL, texto = NULL, id_externo = p_id_externo
                WHERE o.id = p_id AND o.tentativa = p_tentativa AND o.estado = 'enviando'
                RETURNING o.id
            )
            SELECT EXISTS (SELECT 1 FROM aceita)
        $fn$
    """)
    # Releitura após commit de confirmação perdida: a tentativa já saiu de 'enviando'?
    _funcao("whatsapp_envio_resolvido", "uuid, uuid", """
        CREATE FUNCTION public.whatsapp_envio_resolvido(p_id uuid, p_tentativa uuid)
        RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $fn$
            SELECT EXISTS (
                SELECT 1 FROM public.whatsapp_outbox o
                WHERE o.id = p_id AND (o.tentativa <> p_tentativa OR o.estado <> 'enviando')
            )
        $fn$
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION public.whatsapp_envio_resolvido(uuid, uuid);
        DROP FUNCTION public.whatsapp_limpar_marcas(timestamptz, integer, integer, integer);
        DROP FUNCTION public.whatsapp_recuperar_envios(timestamptz, integer);
        DROP FUNCTION public.whatsapp_resolver_envio(uuid, uuid, text, text, timestamptz, integer, timestamptz);
        DROP FUNCTION public.whatsapp_validar_envio(uuid, uuid, timestamptz);
        DROP FUNCTION public.whatsapp_aceitar_envio(uuid, uuid, text);
        DROP FUNCTION public.whatsapp_iniciar_envio(integer, integer, timestamptz);
        DROP FUNCTION public.whatsapp_inbox_concluida(uuid, uuid);
        DROP FUNCTION public.whatsapp_reagendar_inbox(uuid, uuid, timestamptz, timestamptz);
        DROP FUNCTION public.whatsapp_concluir_inbox(uuid, uuid, text, timestamptz);
        DROP FUNCTION public.whatsapp_finalizar_inbox(uuid, uuid, text, timestamptz, text, boolean);
        DROP FUNCTION public.whatsapp_validar_inbox(uuid, uuid, timestamptz);
        DROP FUNCTION public.whatsapp_claim_inbox(timestamptz, integer, integer);
        DROP FUNCTION public.whatsapp_admitir(jsonb, timestamptz, jsonb);
        DROP FUNCTION public.whatsapp_consumir_codigo(text, text);
        ALTER FUNCTION public.whatsapp_consumir_codigo_2a(text, text)
            RENAME TO whatsapp_consumir_codigo;
        GRANT EXECUTE ON FUNCTION public.whatsapp_consumir_codigo(text, text) TO financas_app;
        DROP TRIGGER whatsapp_renovar_vinculo ON public.canais_whatsapp;
        DROP FUNCTION public.whatsapp_renovar_vinculo();
        DROP FUNCTION public.whatsapp_travar_canal(text);
        DROP FUNCTION public.whatsapp_travar_telefone(text);
        DROP TABLE public.whatsapp_outbox;
        DROP TABLE public.whatsapp_inbox;
        ALTER TABLE public.mensagens_whatsapp_processadas DROP COLUMN remetente_id;
        DROP TABLE public.whatsapp_remetentes;
        ALTER TABLE public.canais_whatsapp DROP COLUMN geracao;
        GRANT SELECT, INSERT ON public.mensagens_whatsapp_processadas TO financas_app;
    """)
