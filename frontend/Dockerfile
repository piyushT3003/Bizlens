# BizLens frontend: build the React app, then serve it with nginx.
# nginx also forwards /api to the backend container (see nginx.conf), so the
# browser talks to one origin and no CORS setup is needed.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
