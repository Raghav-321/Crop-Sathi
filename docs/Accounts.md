# Account and photo setup

Run from the Crop-Sathi directory so Streamlit loads .streamlit/config.toml and serves frontend/static/images. See [image credits](../IMAGE_CREDITS.md).

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m streamlit run frontend/app.py --server.address=127.0.0.1
```

Leave API_BASE_URL unset for the built-in local client. For separate services, run `python -m uvicorn backend.main:app` and set API_BASE_URL to the API address in the Streamlit process. For Docker use `docker compose up -d --build --wait`.

## Database

Back up private/accounts.sqlite while stopped before upgrading. The backend creates or upgrades it automatically at first access, including verification status and last login from logged events. ACCOUNT_DB overrides the local path. Existing users migrate to Argon2id on their next successful login. No crop database changes are required.

## Optional settings

Set environment variables in the backend process (Streamlit in local mode). Docker Compose also reads .env. Never commit secrets. Restart services and sign in again after changes.

- To enable administration, inspect the existing users table locally with `SELECT id, identifier FROM users`. Set CROP_ADMIN_ID to the numeric ID of a known trusted account already created in this database. Leave unset otherwise. Clear this setting if replacing the account database. Open Account administration in the sidebar.
- For email codes set SMTP_HOST, SMTP_PORT (implicit TLS, default 465), SMTP_FROM, SMTP_USER and SMTP_PASSWORD.
- For SMS codes set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM to a provisioned SMS sender.
- Use Verify contact in the sidebar or Forgot password on the login screen. Delivery needs a configured provider. Codes expire after ten minutes. Reset revokes all sessions for that user. Registration and login do not require verification. Ten failed logins per identifier or three code requests trigger a 15-minute rolling limit.

Run `python -m pytest tests -q` for regression checks. Delivery tests substitute a local capture function and never send real messages.
