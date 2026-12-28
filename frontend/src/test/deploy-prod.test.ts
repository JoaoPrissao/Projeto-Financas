// @vitest-environment node
// OPS-02 (06-06): os arquivos de deploy de produção não têm árbitro de build.
// Estas invariantes de segurança são conferidas pelo texto dos arquivos.
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import nextConfig from "../../next.config";

// O vitest roda dentro de `frontend/`; o deploy mora na raiz do repositório.
const RAIZ = path.resolve(process.cwd(), "..");

function ler(...partes: string[]): string {
  return readFileSync(path.join(RAIZ, ...partes), "utf-8").replace(/\r\n/g, "\n");
}

/** Bloco de um serviço: da linha `  nome:` até a próxima chave de dois espaços. */
function servico(texto: string, nome: string): string {
  const linhas = texto.split("\n");
  const inicio = linhas.findIndex((linha) => linha === `  ${nome}:`);
  if (inicio === -1) {
    throw new Error(`serviço ${nome} não encontrado`);
  }
  const bloco = [linhas[inicio]];
  for (const linha of linhas.slice(inicio + 1)) {
    if (/^\S/.test(linha) || /^ {2}\S/.test(linha)) {
      break;
    }
    bloco.push(linha);
  }
  return bloco.join("\n");
}

/** Sub-bloco de uma chave de quatro espaços (ex.: `environment`) dentro do serviço. */
function subbloco(bloco: string, chave: string): string {
  const linhas = bloco.split("\n");
  const inicio = linhas.findIndex((linha) => linha === `    ${chave}:`);
  if (inicio === -1) {
    return "";
  }
  const dentro: string[] = [];
  for (const linha of linhas.slice(inicio + 1)) {
    if (/^ {0,4}\S/.test(linha)) {
      break;
    }
    dentro.push(linha);
  }
  return dentro.join("\n");
}

const IP_CADDY = "172.30.0.10";

describe("compose de producao", () => {
  const compose = ler("deploy", "docker-compose.prod.yml");

  it("so o caddy publica portas", () => {
    for (const nome of ["db", "backend", "frontend", "migrar", "whatsapp-worker"]) {
      expect(servico(compose, nome), nome).not.toMatch(/^\s+ports:/m);
    }
    const caddy = servico(compose, "caddy");
    expect(caddy).toContain('"80:80"');
    expect(caddy).toContain('"443:443"');
  });

  it("backend de producao sem codigo montado nem reload", () => {
    const backend = servico(compose, "backend");
    expect(backend).toContain("dockerfile: Dockerfile.prod");
    expect(backend).toContain("context: ../backend");
    expect(backend).not.toContain("--reload");
    expect(backend).not.toContain("../backend:/app");
  });

  it("backend confia so no ip do caddy", () => {
    const backend = servico(compose, "backend");
    const confiavel = backend.match(/FORWARDED_ALLOW_IPS: "([^"]+)"/)?.[1];
    const ipCaddy = servico(compose, "caddy").match(/ipv4_address: (\S+)/)?.[1];
    expect(confiavel).toBe(IP_CADDY);
    expect(ipCaddy).toBe(confiavel);
    expect(compose).toContain("subnet: 172.30.0.0/24");
  });

  it("frontend recebe so o segredo do jwt", () => {
    const frontend = servico(compose, "frontend");
    expect(frontend).not.toMatch(/^\s+env_file:/m);
    const ambiente = subbloco(frontend, "environment");
    expect(ambiente).toContain("AUTH_SECRET_KEY: ${SECRET_KEY}");
    for (const proibido of [
      "DATABASE_URL",
      "POSTGRES_PASSWORD",
      "OPENAI_API_KEY",
      "WHATSAPP_",
    ]) {
      expect(ambiente, proibido).not.toContain(proibido);
    }
  });

  it("backend e worker sem credencial do dono do banco", () => {
    for (const nome of ["backend", "whatsapp-worker"]) {
      const ambiente = subbloco(servico(compose, nome), "environment");
      for (const vazia of [
        'DATABASE_URL_ADMIN: ""',
        'POSTGRES_PASSWORD: ""',
        'APP_DB_PASSWORD: ""',
      ]) {
        expect(ambiente, `${nome} ${vazia}`).toContain(vazia);
      }
    }
    expect(servico(compose, "migrar")).not.toContain('DATABASE_URL_ADMIN: ""');
  });

  it("migrar e worker so por profile", () => {
    const migrar = servico(compose, "migrar");
    expect(migrar).toContain('profiles: ["migrar"]');
    expect(migrar).toContain('["alembic", "upgrade", "head"]');
    expect(servico(compose, "whatsapp-worker")).toContain('profiles: ["whatsapp"]');
  });
});

describe("Caddyfile", () => {
  const caddyfile = ler("deploy", "Caddyfile");

  it("caddy com hsts e rotas", () => {
    expect(caddyfile).toContain(
      'Strict-Transport-Security "max-age=31536000; includeSubDomains"',
    );
    expect(caddyfile).toMatch(
      /handle \/api\/v1\/\* \{[^}]*reverse_proxy backend:8000[^}]*\}/,
    );
    expect(caddyfile).toContain("reverse_proxy frontend:3000");
    expect(caddyfile).toContain("{$DOMINIO}");
    expect(caddyfile).not.toContain("trusted_proxies");
    expect(caddyfile).not.toContain("/docs");
  });
});

describe("init do banco", () => {
  it("init do banco le a senha do ambiente", () => {
    const script = ler("deploy", "db-init", "01-app-role.sh");
    expect(script).toMatch(/set -eu/);
    expect(script).toContain("ON_ERROR_STOP=1");
    expect(script).toContain("APP_DB_PASSWORD");
    expect(script).not.toContain("financas_app_dev");
  });
});

describe("README do deploy", () => {
  const readme = ler("deploy", "README.md");
  const compose = ler("deploy", "docker-compose.prod.yml");
  const modelo = readme.match(/```env\n([\s\S]*?)```/)?.[1] ?? "";
  const chaves = modelo
    .split("\n")
    .map((linha) => linha.match(/^([A-Z0-9_]+)=/)?.[1])
    .filter((chave): chave is string => Boolean(chave));

  it("modelo de .env cobre toda variavel obrigatoria do compose", () => {
    const usadas = [...compose.matchAll(/\$\{([A-Z0-9_]+)\}/g)].map((m) => m[1]);
    expect(usadas.length).toBeGreaterThan(0);
    for (const chave of usadas) {
      expect(chaves, chave).toContain(chave);
    }
    for (const chave of ["DATABASE_URL", "DATABASE_URL_ADMIN", "AMBIENTE"]) {
      expect(chaves, chave).toContain(chave);
    }
  });

  it("modelo de .env nao traz segredo real", () => {
    expect(modelo).toContain("TROCAR");
    expect(modelo).not.toMatch(/financas123|financas_app_dev/);
  });

  it("comandos do README batem com o compose", () => {
    const profiles = [...readme.matchAll(/--profile (\w+)/g)].map((m) => m[1]);
    expect(profiles.length).toBeGreaterThan(0);
    for (const profile of profiles) {
      expect(compose, profile).toContain(`profiles: ["${profile}"]`);
    }
    expect(readme).toContain("run --rm migrar");
    expect(readme).toContain("up -d whatsapp-worker");
  });
});

describe("imagem do frontend", () => {
  // O vitest roda dentro de `frontend/`: o Dockerfile e o .dockerignore moram aqui.
  const lerFrontend = (nome: string): string =>
    readFileSync(path.join(process.cwd(), nome), "utf-8").replace(/\r\n/g, "\n");

  it("next sai em standalone", () => {
    expect(nextConfig.output).toBe("standalone");
  });

  it("dockerfile do frontend", () => {
    const dockerfile = lerFrontend("Dockerfile");
    expect(dockerfile).toContain("npm ci");
    expect(dockerfile).toContain("npm run build");
    expect(dockerfile).toContain("NODE_ENV=production");
    expect(dockerfile).toContain("USER node");
    expect(dockerfile).toContain('CMD ["node", "server.js"]');
    expect(dockerfile).toContain(".next/standalone");
    expect(dockerfile).toContain(".next/static");
    expect(dockerfile).not.toMatch(/^COPY .*\/public/m);
    for (const argumento of [
      "NEXT_PUBLIC_FONTE_DADOS",
      "NEXT_PUBLIC_API_URL",
      "NEXT_PUBLIC_WHATSAPP_NUMERO",
    ]) {
      expect(dockerfile, argumento).toContain(`ARG ${argumento}`);
    }
    expect(dockerfile).not.toContain("SECRET_KEY");
  });

  it("dockerignore do frontend", () => {
    const linhas = lerFrontend(".dockerignore").split("\n");
    for (const linha of ["node_modules", ".next", ".env", ".env.*", "coverage"]) {
      expect(linhas, linha).toContain(linha);
    }
  });
});

describe("imagem de producao do backend", () => {
  const regras = (texto: string): string[] =>
    texto
      .split("\n")
      .map((linha) => linha.trim())
      .filter((linha) => linha !== "" && !linha.startsWith("#"));

  const excluiCaminho = (regra: string, caminho: string): boolean => {
    const limpa = regra.trim();
    if (limpa === "" || limpa.startsWith("!")) {
      return false;
    }
    const padrao = limpa.replace(/^\/+|\/+$/g, "");
    if (padrao === "") {
      return false;
    }
    const fonte = padrao.replace(/\*\*|\*|\?|[.+^${}()|[\]\\]/g, (trecho) => {
      if (trecho === "**") return ".*";
      if (trecho === "*") return "[^/]*";
      if (trecho === "?") return "[^/]";
      return `\\${trecho}`;
    });
    const regex = new RegExp(`^${fonte}$`);
    const partes = caminho.replace(/^\/+|\/+$/g, "").split("/").filter(Boolean);
    let acumulado = "";
    for (const parte of partes) {
      acumulado = acumulado === "" ? parte : `${acumulado}/${parte}`;
      if (regex.test(acumulado)) {
        return true;
      }
    }
    return false;
  };

  it("requirements de producao sem pytest e com o que o migrar e o envio usam", () => {
    const requirements = ler("backend", "requirements.txt");
    expect(requirements).not.toMatch(/^pytest/m);
    expect(requirements).toMatch(/^httpx==/m);
    expect(requirements).toMatch(/^alembic==/m);
    expect(requirements).toMatch(/^psycopg2-binary==/m);
  });

  it("requirements-dev traz o runtime mais o pytest", () => {
    const dev = ler("backend", "requirements-dev.txt");
    expect(regras(dev)).toContain("-r requirements.txt");
    expect(dev).toMatch(/^pytest==/m);
    expect(dev).toMatch(/^pytest-asyncio==/m);
  });

  it("dockerfile de producao instala so o runtime e o de dev instala o dev", () => {
    const prod = ler("backend", "Dockerfile.prod");
    expect(prod).toContain("-r requirements.txt");
    expect(prod).not.toContain("requirements-dev");
    expect(ler("backend", "Dockerfile")).toContain("-r requirements-dev.txt");
  });

  it("dockerignore de producao tira o codigo de teste e mantem o que o migrar usa", () => {
    const linhas = regras(ler("backend", "Dockerfile.prod.dockerignore"));
    for (const linha of [
      "tests/",
      "pytest.ini",
      "requirements-dev.txt",
      ".env",
      ".env.*",
    ]) {
      expect(linhas, linha).toContain(linha);
    }
    for (const caminho of [
      "app",
      "app/main.py",
      "alembic",
      "alembic/env.py",
      "alembic.ini",
    ]) {
      for (const regra of linhas) {
        expect(
          excluiCaminho(regra, caminho),
          `regra "${regra}" nao pode excluir "${caminho}"`,
        ).toBe(false);
      }
    }
  });

  it("regra de exclusao reconhece as formas do dockerignore", () => {
    for (const [regra, caminho] of [
      ["app", "app"],
      ["app", "app/main.py"],
      ["/app/", "app/main.py"],
      ["alembic", "alembic"],
      ["alembic", "alembic/env.py"],
      ["alembic.ini", "alembic.ini"],
      ["*", "app/main.py"],
      ["**", "alembic/env.py"],
      ["a*", "alembic.ini"],
      ["ap?", "app/main.py"],
    ] as const) {
      expect(excluiCaminho(regra, caminho), `${regra} -> ${caminho}`).toBe(true);
    }
    for (const [regra, caminho] of [
      ["!app", "app"],
      ["!alembic/", "alembic/env.py"],
      ["tests/", "app"],
      ["*.pyc", "app/main.py"],
      [".env.*", "alembic.ini"],
      ["__pycache__/", "alembic/env.py"],
    ] as const) {
      expect(excluiCaminho(regra, caminho), `${regra} -> ${caminho}`).toBe(false);
    }
  });
});
