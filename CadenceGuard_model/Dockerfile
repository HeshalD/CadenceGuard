# Multi-stage lightweight CPU Dockerfile for CadenceGuard Component C Inference API
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000

WORKDIR /app

# Install system dependencies (build-essential needed for some scikit-learn wheels if any)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install PyTorch CPU first to keep image lightweight (< 200MB instead of 3GB CUDA)
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Copy requirements and install remaining dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code and inference wrapper
COPY src/ ./src/
COPY inference_api.py .

# Copy only the Variant 3 winning models and artifacts
COPY outputs/variant3/models/stage1_artifacts.joblib ./outputs/variant3/models/
COPY outputs/variant3/models/stage1_lstm_ae.pt ./outputs/variant3/models/
COPY outputs/variant3/models/stage2_transformer_reg.pt ./outputs/variant3/models/
COPY outputs/variant3/models/stage3_random_forest.joblib ./outputs/variant3/models/

# Expose API port
EXPOSE 8000

# Health check probe for AWS ECS / ALB
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Start Uvicorn ASGI server
CMD ["uvicorn", "inference_api:app", "--host", "0.0.0.0", "--port", "8000"]
