FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=10000 HOST=0.0.0.0
COPY requirements-http.txt ./
RUN pip install --no-cache-dir -r requirements-http.txt
COPY Mcp_server ./mcp_server
COPY Tools ./tools
EXPOSE 10000
CMD ["sh","-c","exec uvicorn mcp_server.http_server:application --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
