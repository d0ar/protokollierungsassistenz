# Build stage
FROM node:22-alpine AS builder

WORKDIR /app

# Copy package files
COPY package.json package-lock.json* ./

# Install dependencies
RUN npm ci

# Copy source files
COPY . .

# Build the application
RUN npm run build

# Production stage: nginx without root (user nginx, port 8080), so the container can drop
# all capabilities and run with a read-only file system (IT-Sicherheitskonzept B4)
FROM nginxinc/nginx-unprivileged:alpine

# Copy built files to nginx
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy nginx config as template (envsubst substitutes ${NGINX_RESOLVER} at container startup)
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY security-headers.conf /etc/nginx/security-headers.conf

# Default DNS resolver: Docker's embedded DNS (works for Docker Compose / standalone Docker)
# Override via env var for other environments (e.g. Kubernetes sets kube-dns)
ENV NGINX_RESOLVER=127.0.0.11

# Default backend address: Docker Compose service name
# Override for K8s with FQDN (e.g. backend.tops.svc.cluster.local:8010)
ENV NGINX_BACKEND=backend:8010

EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]
