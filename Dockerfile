FROM python:3.11-slim

WORKDIR /app

# Linux ortamında Türkçe UTF-8 PDF çıktısı için DejaVu fontlarını kur
RUN apt-get update && \
    apt-get install -y --no-install-recommends fonts-dejavu-core && \
    rm -rf /var/lib/apt/lists/*

# HuggingFace cache klasörüne yazma izni ver
ENV HF_HOME=/tmp/huggingface
ENV TRANSFORMERS_CACHE=/tmp/huggingface

# Önce bağımlılıkları kur (Docker katman önbelleği için)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Tüm proje dosyalarını konteynere kopyala
COPY . .

# Hugging Face Spaces varsayılan olarak 7860 portunu dinler
EXPOSE 7860

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860"]
