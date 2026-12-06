# Production image for the Next.js frontend (standalone output, ~150 MB).
#
# NEXT_PUBLIC_* values are compiled into the bundle at build time. Put them in
# frontend/.env.production (same keys as .env.local.example) before building:
#   docker build -t care360-web --build-arg CSP_ENFORCE=true frontend
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
ARG CSP_ENFORCE=false
ENV NEXT_TELEMETRY_DISABLED=1 NEXT_OUTPUT=standalone CSP_ENFORCE=${CSP_ENFORCE}
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=8080 HOSTNAME=0.0.0.0
RUN addgroup -S app && adduser -S app -G app
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
COPY --from=build --chown=app:app /app/public ./public
USER app
EXPOSE 8080
CMD ["node", "server.js"]
