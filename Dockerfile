FROM node:24-slim AS client
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ .
RUN npm run bundle

FROM python:3.13-slim
WORKDIR /app
COPY requirements*.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY deepmine/ deepmine/
COPY example/ example/
COPY bridge/ bridge/
COPY --from=client /web/public-build /app/public
ENV DM_STATIC=/app/public DM_DATA=/data
CMD ["uvicorn","deepmine.api:app","--host","0.0.0.0","--port","8000"]
