FROM node:24-slim
WORKDIR /app
COPY apps/frontend/package*.json ./
RUN npm ci
COPY apps/frontend/ ./
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
