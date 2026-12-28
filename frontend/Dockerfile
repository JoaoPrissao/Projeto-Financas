# Imagem de produção do frontend (OPS-02). As variáveis NEXT_PUBLIC_* são
# embutidas no build; o segredo do JWT vem do ambiente em execução, nunca da imagem.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG NEXT_PUBLIC_FONTE_DADOS=api
ARG NEXT_PUBLIC_API_URL=http://backend:8000/api/v1
ARG NEXT_PUBLIC_WHATSAPP_NUMERO=
ENV NEXT_PUBLIC_FONTE_DADOS=$NEXT_PUBLIC_FONTE_DADOS
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_WHATSAPP_NUMERO=$NEXT_PUBLIC_WHATSAPP_NUMERO
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
