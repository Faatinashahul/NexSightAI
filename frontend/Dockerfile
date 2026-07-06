# DIOS frontend (Next.js) — builds in Cloud Build, runs on Cloud Run.
FROM node:20-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:20-slim AS run
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/.next ./.next
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/package.json ./package.json
COPY --from=build /app/next.config.js ./next.config.js
COPY --from=build /app/public ./public
# Cloud Run provides $PORT; Next reads it. DIOS_API_URL points at the backend service.
ENV PORT=8080
CMD ["npm", "run", "start"]
