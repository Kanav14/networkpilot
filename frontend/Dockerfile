# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS deps
WORKDIR /w
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /w
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /w/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
# The runtime only needs node. Removing npm drops its bundled packages from the image and shrinks the attack surface.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
COPY --from=build --chown=node:node /w/.next/standalone ./
COPY --from=build --chown=node:node /w/.next/static ./.next/static
COPY --from=build --chown=node:node /w/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
