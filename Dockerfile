# Match the Python minor version used to serialize both pipelines.
FROM python:3.13-slim
# All subsequent relative paths start here.
WORKDIR /app
# Tree libraries use the OpenMP runtime for CPU work.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
# Cache dependencies separately from the source so UI changes rebuild quickly.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Only service code goes into the image. Compose supplies data at runtime.
COPY backend/ backend/
COPY frontend/ frontend/
COPY rules/ rules/
COPY src/ src/
COPY .streamlit/config.toml .streamlit/config.toml
# These are internal service ports. Compose maps them to the host.
EXPOSE 8000 8501
# The frontend overrides this default command in compose.yaml.
CMD ["uvicorn","backend.main:app","--host","0.0.0.0","--port","8000"]
