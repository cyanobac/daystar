# Daystar frontend — production image.
#
# Multi-stage: build the static SPA with Node, then serve it with nginx, which
# also reverse-proxies /api/* to the api service (single origin, no CORS).
# The dev workflow does NOT use this image — the compose override runs the Vite
# dev server in a node container for HMR instead.

# --- build stage ---
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- serve stage ---
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
