FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=10000 HOST=0.0.0.0
# External LGPL Boardview backend, copied as separate unchanged source checkout.
# For production: pin THERMETERY_REF to an audited commit SHA, not main.
ARG THERMETERY_REF=main
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
RUN git clone https://github.com/Thermetery-Technology-LLC/thermetery-boardview.git /opt/thermetery-boardview \
 && cd /opt/thermetery-boardview && git checkout "${THERMETERY_REF}"
ENV ARIES_BOARDVIEW_LIB=/opt/thermetery-boardview
COPY requirements-http.txt ./
RUN pip install --no-cache-dir -r requirements-http.txt
COPY mcp_server ./mcp_server
COPY Tools ./tools
EXPOSE 10000
CMD ["sh","-c","exec uvicorn mcp_server.http_server:application --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
