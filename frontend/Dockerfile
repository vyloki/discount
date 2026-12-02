# Production Dockerfile for Next.js frontend
# Uses node:20-slim as a build stage then serves with a lightweight server

# Build stage
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json* pnpm-lock.yaml* yarn.lock* ./
# Install dependencies (npm by default) and build
RUN npm ci --silent || true
COPY . .
RUN npm run build

# Production stage
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
# If using Next.js start (server), copy .next and node_modules
COPY --from=builder /app/.next .next
COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/node_modules ./node_modules
EXPOSE 3000
CMD ["npm", "run", "start"]
