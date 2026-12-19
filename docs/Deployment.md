# Deployment checklist

1. Run tests in the root folder. Check /health and both model modes before release.
2. Keep the two trusted joblib pipelines, metadata.json and agriculture.sqlite from one build together. Never load externally submitted pickle or joblib files.
3. Docker builds the environment and application code. The API health check waits for both models. Compose mounts the models and data/reference directories read-only. The frontend uses API_BASE_URL supplied by Compose. The .env.example file illustrates the local variable.
4. Use docker compose up -d --build --wait to start. Use docker compose down to stop. If a port is busy, stop the local Python server or change the host side of the port mapping. Keep the internal API URL unchanged.
5. A 422 indicates invalid input or an unsupported combination. A 503 indicates missing or incompatible artifacts or a database issue. Rebuild from trusted inputs and restart the API. Check docker compose logs api.
6. Before public deployment, validate source rights, crop units, geography and local agronomic guidance. Add HTTPS, access control, rate limits, monitoring and a retention policy for requests. Keep API docs and debug features private as appropriate. Never log free-text farm details unnecessarily.
7. For a new release, freeze a later observed test period before tuning. Compare group errors and baselines, then version the new snapshot together with the fitted pipelines. Keep the previous bundle for rollback.

## Render API and Streamlit Community Cloud

Use the Crop-Sathi repository root for both services. Only deploy trusted revisions because the API deserializes the included model files.

1. On Render, create a Python web service. Set PYTHON_VERSION to 3.13.5. Build with `pip install -r backend/requirements.txt` and start with `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`. Set the health check path to `/health`. This setup uses the native Python runtime. The local Dockerfile expects Compose to mount the model and database directories.
2. Confirm the deployed HTTPS URL returns a successful response at `/health`. Check `/docs` and both prediction modes before sharing.
3. In Streamlit Community Cloud choose the main branch, `frontend/app.py` and Python 3.13. Streamlit uses `frontend/requirements.txt`. Add a top-level entry in Advanced settings under Secrets, replacing the placeholder with the actual API URL.

```toml
API_BASE_URL = "https://your-service.onrender.com"
```

4. Check the Crop Explorer, both yield modes and optimization. A local loopback URL or Compose service name cannot reach the hosted API. Keep secrets out of Git and never bypass certificate checks.
