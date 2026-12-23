FROM node:22-alpine AS build
WORKDIR /web
COPY package*.json .
RUN --mount=type=cache,target=/root/.npm npm ci --prefer-offline --no-audit --fetch-retries=3
COPY . .
RUN npm run build
FROM nginx:latest
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
