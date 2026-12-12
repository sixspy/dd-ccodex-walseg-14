FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Vue 全局构建已随仓库 static/assets/vendor 入库；仅在文件缺失时才联网补取，
# 补取失败也不阻断镜像构建（本地/离线评测优先使用入库 vendor）。
RUN mkdir -p /app/static/assets/vendor && \
    if [ ! -s /app/static/assets/vendor/vue.global.prod.js ]; then \
      curl -fsSL -o /app/static/assets/vendor/vue.global.prod.js \
        https://unpkg.com/vue@3/dist/vue.global.prod.js || \
      echo "WARN: vue.global.prod.js missing and remote fetch failed"; \
    fi
RUN mkdir -p /data
ENV WALSEG_DB=/data/walseg.sqlite
ENV WALSEG_FIXTURES=/app/fixtures
ENV PYTHONPATH=/app/backend
EXPOSE 15411
CMD ["uvicorn", "walseg.app:app", "--host", "0.0.0.0", "--port", "15411"]
