#!/usr/bin/env python3
"""Prepare the Odoo database once, then replace this process with the Odoo server.

This file runs inside the official Odoo image. It does not print passwords.
"""

import configparser
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HOST = os.environ.get("HOST", "odoo-db")
PORT = int(os.environ.get("PORT", "5432"))
USER = os.environ.get("USER", "odoo")
PASSWORD = os.environ.get("PASSWORD", "")
DB_NAME = os.environ.get("ODOO_DB", "gulftrade")
ADMIN_PASSWORD = os.environ.get("ODOO_PASSWORD", "")
MASTER_PASSWORD = os.environ.get("ODOO_MASTER_PASSWORD", "local-odoo-master-change-me")
MODULES = "sale_management,purchase,stock,crm,contacts"
CONF_PATH = Path("/var/lib/odoo/gulftrade.conf")
PASSWORD_MARK = Path("/var/lib/odoo/.admin_password_sha256")


def log(message: str) -> None:
    print(message, flush=True)


def wait_for_postgres() -> None:
    log(f"Waiting for PostgreSQL at {HOST}:{PORT}")
    for attempt in range(1, 61):
        try:
            with socket.create_connection((HOST, PORT), timeout=2):
                log("PostgreSQL port is open")
                return
        except OSError:
            time.sleep(2)
    raise SystemExit("PostgreSQL did not become reachable")


def connect(database: str):
    import psycopg2

    connection = psycopg2.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, dbname=database)
    connection.autocommit = True
    return connection


def ensure_database() -> None:
    connection = connect("postgres")
    cursor = connection.cursor()
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,))
    if cursor.fetchone() is None:
        log(f"Creating Odoo database {DB_NAME}")
        cursor.execute(f'CREATE DATABASE "{DB_NAME}" OWNER "{USER}"')
    cursor.close()
    connection.close()


def module_installed() -> bool:
    connection = connect(DB_NAME)
    cursor = connection.cursor()
    cursor.execute("SELECT to_regclass('public.ir_module_module')")
    if cursor.fetchone()[0] is None:
        cursor.close()
        connection.close()
        return False
    cursor.execute("SELECT state FROM ir_module_module WHERE name = 'sale_management'")
    row = cursor.fetchone()
    cursor.close()
    connection.close()
    return bool(row and row[0] == "installed")


def write_config() -> None:
    import odoo

    addons = Path(odoo.__file__).resolve().parent / "addons"
    extra = Path("/mnt/extra-addons")
    addons_path = str(addons)
    if extra.is_dir():
        addons_path = f"{addons},{extra}"
    parser = configparser.ConfigParser()
    parser["options"] = {
        "addons_path": addons_path,
        "data_dir": "/var/lib/odoo",
        "admin_passwd": MASTER_PASSWORD,
        "db_host": HOST,
        "db_port": str(PORT),
        "db_user": USER,
        "db_password": PASSWORD,
        "db_name": DB_NAME,
        "dbfilter": f"^{DB_NAME}$",
        "list_db": "False",
        "proxy_mode": "True",
        "without_demo": "all",
    }
    CONF_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CONF_PATH.open("w", encoding="utf-8") as handle:
        parser.write(handle)
    os.chmod(CONF_PATH, 0o600)
    if shutil.which("gosu"):
        import pwd

        account = pwd.getpwnam("odoo")
        os.chown(CONF_PATH, account.pw_uid, account.pw_gid)


def odoo_command(*args: str) -> list[str]:
    command = ["odoo", *args]
    if shutil.which("gosu"):
        return ["gosu", "odoo", *command]
    return command


def run_odoo(*args: str) -> None:
    subprocess.run(odoo_command(*args), check=True)


def install_modules() -> None:
    if module_installed():
        log("Odoo sales module is already installed")
        return
    log(f"Installing Odoo modules: {MODULES}")
    run_odoo("-c", str(CONF_PATH), "-d", DB_NAME, "-i", MODULES, "--without-demo=all", "--stop-after-init")


def set_admin_password() -> None:
    if not ADMIN_PASSWORD:
        raise SystemExit("ODOO_PASSWORD is empty. Set it in the repository .env file.")
    digest = hashlib.sha256(ADMIN_PASSWORD.encode("utf-8")).hexdigest()
    if PASSWORD_MARK.is_file() and PASSWORD_MARK.read_text(encoding="utf-8").strip() == digest:
        log("Odoo admin password already matches the environment")
        return
    log("Setting the Odoo admin password from ODOO_PASSWORD")
    script = (
        "user = env['res.users'].search([('login', '=', 'admin')], limit=1)\n"
        f"user.write({{'password': {ADMIN_PASSWORD!r}}})\n"
        "env.cr.commit()\n"
    )
    subprocess.run(
        odoo_command("shell", "-c", str(CONF_PATH), "-d", DB_NAME, "--no-http"),
        input=script,
        text=True,
        check=True,
    )
    PASSWORD_MARK.write_text(digest, encoding="utf-8")
    os.chmod(PASSWORD_MARK, 0o600)


def main() -> None:
    if not PASSWORD:
        raise SystemExit("PASSWORD is empty. Docker Compose must pass the Odoo database password.")
    wait_for_postgres()
    ensure_database()
    write_config()
    install_modules()
    set_admin_password()
    log("Starting Odoo")
    os.execvp(odoo_command("-c", str(CONF_PATH), "-d", DB_NAME)[0], odoo_command("-c", str(CONF_PATH), "-d", DB_NAME))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        log(f"Odoo command failed with exit code {exc.returncode}")
        sys.exit(exc.returncode)
