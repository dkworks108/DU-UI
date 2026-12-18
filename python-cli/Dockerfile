FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/dkworks108/DU-UI"
LABEL org.opencontainers.image.description="DU UI (dubant) — Zero-config controller for ESP32 robots (Non-Commercial Use Only)"
LABEL org.opencontainers.image.licenses="PolyForm-Noncommercial-1.0.0"

WORKDIR /app
COPY . /app

RUN pip install --no-cache-dir .

ENTRYPOINT ["dubant"]
CMD ["--help"]

