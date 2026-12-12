import os

os.environ["GTO_SKIP_STARTUP"] = "1"
os.environ["JWT_SECRET"] = "test-secret-value-not-production"
os.environ["ADMIN_PASSWORD"] = "test-admin-password"
os.environ["ODOO_PASSWORD"] = "test-odoo-password"
os.environ["DATABASE_URL"] = "postgresql+psycopg://gulftrade:test@127.0.0.1:1/gulftradeos"
os.environ["ODOO_URL"] = "http://127.0.0.1:9"
os.environ["N8N_INBOUND_SECRET"] = "test-n8n-secret"
os.environ["ENVIRONMENT"] = "local"
os.environ["OPENAI_API_KEY"] = ""
