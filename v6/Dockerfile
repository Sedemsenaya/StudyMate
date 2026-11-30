# StudyMate v6 web app in one container.
#   docker build -t studymate .
#   docker run -p 8550:8550 -v studymate-data:/data studymate      -> http://localhost:8550
# The server has no GPU, so people use their own Kaggle GPU (or No AI).
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git nodejs npm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /studymate
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install --with-deps chromium

# icon libraries (optional extras the engine uses when they are there)
COPY engine/assets/package.json engine/assets/package.json
RUN git clone --depth 1 https://github.com/excalidraw/excalidraw-libraries engine/assets/excalidraw-libraries \
    && git clone --depth 1 https://github.com/duerrsimon/bioicons engine/assets/bioicons \
    && npm install --prefix engine/assets --no-audit --no-fund

COPY . .

ENV STUDYMATE_HOME=/data \
    STUDYMATE_LOCAL_AI=0 \
    HOST=0.0.0.0 \
    PORT=8550 \
    PYTHONUNBUFFERED=1
RUN mkdir -p /data && chmod 777 /data /studymate/engine/assets
EXPOSE 8550
CMD ["python", "app/main.py", "--web"]
