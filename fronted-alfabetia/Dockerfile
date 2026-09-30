# ============================================================
# Dockerfile – Frontend AlfabetIA Rural (React + Vite → Nginx)
# ============================================================
# Stage 1: build del proyecto Vite
# Stage 2: servir con Nginx ultra-ligero
# ============================================================

# ---------- Stage 1: build ----------
FROM node:20-alpine AS builder

WORKDIR /app

# Copiar package files primero (mejor cache)
COPY package.json package-lock.json ./

# Instalar dependencias
RUN npm ci --silent

# Copiar código fuente
COPY . .

# Build de producción
# VITE_API_URL se pasa en tiempo de build via ARG
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL

RUN npm run build

# ---------- Stage 2: nginx ----------
FROM nginx:1.27-alpine AS runtime

LABEL description="Frontend AlfabetIA Rural - React + Nginx"

# Copiar config de nginx personalizada
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copiar el build de Vite
COPY --from=builder /app/dist /usr/share/nginx/html

# Nginx escucha en 80 (el proxy reverso maneja SSL)
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
