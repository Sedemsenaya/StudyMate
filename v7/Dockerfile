# StudyMate v7 web app in one container. Works on x86 and on Oracle's Arm (Ampere) servers.
#   docker compose up -d --build          (see docker-compose.yml and DEPLOY.md)
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git nodejs npm tini \
        libcairo2 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /studymate
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && PLAYWRIGHT_BROWSERS_PATH=/ms-playwright python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# icon libraries and the Kokoro voice model, baked into the image so nothing downloads while people wait
COPY engine/assets/package.json engine/assets/package.json
RUN git clone --depth 1 https://github.com/excalidraw/excalidraw-libraries engine/assets/excalidraw-libraries \
    && git clone --depth 1 https://github.com/duerrsimon/bioicons engine/assets/bioicons \
    && rm -rf engine/assets/excalidraw-libraries/.git engine/assets/bioicons/.git \
    && npm install --prefix engine/assets --no-audit --no-fund
RUN mkdir -p engine/assets/voices && python -c "import urllib.request as u; \
b='https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/'; \
[u.urlretrieve(b+f, 'engine/assets/voices/'+f) for f in ('kokoro-v1.0.int8.onnx', 'voices-v1.0.bin')]"

COPY . .

# run as a normal user, not root
RUN useradd --create-home --uid 1000 studymate \
    && mkdir -p /data && chown -R studymate:studymate /data /studymate/engine/assets
USER studymate

ENV STUDYMATE_HOME=/data \
    HOST=0.0.0.0 \
    PORT=8550 \
    PYTHONUNBUFFERED=1
EXPOSE 8550
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8550/healthz', timeout=5)"
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "app/main.py"]
