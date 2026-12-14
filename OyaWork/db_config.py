"""
Database connection settings, built from the environment.

Kept apart from settings.py so it can be tested on its own. It exists because
the original one-liner silently produced a wrong connection whenever:

* the database password contained a URL character (@ # / : ? % ...), as Supabase
  passwords often do. dj_database_url then read part of the password as the host
  (e.g. "p@ss#word" -> host "ss"), so every query failed with "could not
  translate host name" and the API answered /api/health/ with 503 and every
  other endpoint with 500;
* the URL was pasted with quotes, spaces or a trailing newline;
* SSL was forced on for a Postgres server on the same machine (DEBUG off),
  which local Postgres installs don't offer.
"""
import os
from urllib.parse import quote, unquote

import dj_database_url

LOCAL_HOSTS = {"", "localhost", "127.0.0.1", "::1"}
PLACEHOLDERS = ("[YOUR-PASSWORD]", "<PASSWORD>", "YOUR-PASSWORD", "[PASSWORD]")


class DatabaseURLError(RuntimeError):
    pass


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def clean_database_url(url):
    """Return the URL with the user name and password percent-encoded.

    Accepts both an already-encoded URL and one with the raw password pasted in.
    The host part is whatever follows the LAST "@", because a host never
    contains "@" but a password may.
    """
    url = (url or "").strip().strip('"').strip("'").strip()
    if not url or "://" not in url:
        return url
    scheme, rest = url.split("://", 1)
    if scheme == "sqlite" or "@" not in rest:
        return url
    userinfo, _, hostpart = rest.rpartition("@")
    user, sep, password = userinfo.partition(":")
    # unquote first so an already-encoded password isn't encoded twice
    user = quote(unquote(user), safe="")
    password = quote(unquote(password), safe="") if sep else ""
    return f"{scheme}://{user}{':' + password if sep else ''}@{hostpart}"


def build_url_from_parts():
    """The older DB_NAME / DB_USER / DB_PASSWORD / DB_HOST / DB_PORT variables."""
    return "postgres://{user}:{password}@{host}:{port}/{name}".format(
        user=quote(os.getenv("DB_USER", ""), safe=""),
        password=quote(os.getenv("DB_PASSWORD", ""), safe=""),
        host=os.getenv("DB_HOST", "localhost").strip(),
        port=os.getenv("DB_PORT", "5432").strip(),
        name=quote(os.getenv("DB_NAME", "").strip(), safe=""),
    )


def database_config(base_dir):
    raw = os.getenv("DATABASE_URL", "")
    url = clean_database_url(raw)
    if not url and os.getenv("DB_NAME"):
        url = build_url_from_parts()
    if not url:
        url = f"sqlite:///{base_dir / 'db.sqlite3'}"

    if any(p in url for p in PLACEHOLDERS):
        raise DatabaseURLError(
            "DATABASE_URL still contains the [YOUR-PASSWORD] placeholder from Supabase. "
            "Replace it with your real database password."
        )

    is_postgres = url.startswith(("postgres://", "postgresql://"))
    try:
        config = dj_database_url.parse(
            url,
            conn_max_age=int(os.getenv("DB_CONN_MAX_AGE", "60")),
            conn_health_checks=True,
        )
    except Exception as exc:  # unknown scheme, bad port, ...
        raise DatabaseURLError(f"DATABASE_URL could not be read: {exc}") from exc

    if not is_postgres:
        return config

    host = (config.get("HOST") or "").strip()
    if host.startswith("/"):  # unix socket
        host = ""
    # Remote databases (Supabase) need SSL; a Postgres on this machine usually has none.
    if env_bool("DB_SSL_REQUIRE", host not in LOCAL_HOSTS):
        config.setdefault("OPTIONS", {})["sslmode"] = "require"
    # Fail in seconds instead of hanging until gunicorn kills the worker.
    config.setdefault("OPTIONS", {}).setdefault("connect_timeout", int(os.getenv("DB_CONNECT_TIMEOUT", "10")))

    # Supabase's transaction pooler (port 6543) does not support server-side cursors.
    if env_bool("DB_USE_TRANSACTION_POOLER", str(config.get("PORT")) == "6543"):
        config["DISABLE_SERVER_SIDE_CURSORS"] = True
        config["CONN_MAX_AGE"] = 0
    return config


def describe(config):
    """Connection details without the password, for logs and the check_db command."""
    return {
        "engine": config.get("ENGINE"),
        "host": config.get("HOST"),
        "port": config.get("PORT"),
        "name": config.get("NAME"),
        "user": config.get("USER"),
        "password_set": bool(config.get("PASSWORD")),
        "sslmode": (config.get("OPTIONS") or {}).get("sslmode", "off"),
    }
