## build stage ##
FROM node:24-alpine@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4 AS builder

WORKDIR /app

COPY package.json package-lock.json .npmrc ./
RUN npm ci

# Same origin as the page: the gateway routes /api and /socket.io to the backend
ARG VITE_API_URL=/api/v1
ARG VITE_SOCKET_URL=/

COPY . .
RUN npm run build

## run stage ##
FROM nginxinc/nginx-unprivileged:stable-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 8080

ENTRYPOINT ["nginx", "-g", "daemon off;"]
