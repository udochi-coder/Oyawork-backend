import os
from pathlib import Path
from unittest import mock

from django.db import OperationalError
from django.test import SimpleTestCase, TestCase

from OyaWork.db_config import DatabaseURLError, clean_database_url, database_config

BASE = Path("/tmp")


def config_for(**env):
    keys = ("DATABASE_URL", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_SSL_REQUIRE")
    clean = {k: v for k, v in os.environ.items() if k not in keys}
    with mock.patch.dict(os.environ, {**clean, **env}, clear=True):
        return database_config(BASE)


SUPA_HOST = "aws-0-eu-west-2.pooler.supabase.com"


class DatabaseURLTest(SimpleTestCase):
    def test_raw_password_with_url_characters(self):
        cfg = config_for(DATABASE_URL=f"postgresql://postgres.abcd:p@ss#w/rd?1@{SUPA_HOST}:5432/postgres")
        self.assertEqual(cfg["HOST"], SUPA_HOST)
        self.assertEqual(cfg["PORT"], 5432)
        self.assertEqual(cfg["USER"], "postgres.abcd")
        self.assertEqual(cfg["PASSWORD"], "p@ss#w/rd?1")
        self.assertEqual(cfg["NAME"], "postgres")
        self.assertEqual(cfg["OPTIONS"]["sslmode"], "require")

    def test_already_encoded_password_not_double_encoded(self):
        cfg = config_for(DATABASE_URL=f"postgresql://postgres.abcd:p%40ss%23w@{SUPA_HOST}:5432/postgres")
        self.assertEqual(cfg["PASSWORD"], "p@ss#w")

    def test_quotes_and_whitespace_stripped(self):
        cfg = config_for(DATABASE_URL=f' "postgresql://postgres.abcd:secret@{SUPA_HOST}:5432/postgres"\n')
        self.assertEqual(cfg["HOST"], SUPA_HOST)

    def test_placeholder_password_is_reported(self):
        with self.assertRaises(DatabaseURLError):
            config_for(DATABASE_URL=f"postgresql://postgres.abcd:[YOUR-PASSWORD]@{SUPA_HOST}:5432/postgres")

    def test_db_parts_fallback_encodes_password(self):
        cfg = config_for(DB_NAME="oyawork", DB_USER="me", DB_PASSWORD="a@b#c/d", DB_HOST="localhost", DB_PORT="5432")
        self.assertEqual((cfg["HOST"], cfg["PASSWORD"], cfg["NAME"]), ("localhost", "a@b#c/d", "oyawork"))
        self.assertNotIn("sslmode", cfg["OPTIONS"])  # local Postgres has no SSL

    def test_transaction_pooler(self):
        cfg = config_for(DATABASE_URL=f"postgresql://u:p@{SUPA_HOST}:6543/postgres")
        self.assertTrue(cfg["DISABLE_SERVER_SIDE_CURSORS"])
        self.assertEqual(cfg["CONN_MAX_AGE"], 0)

    def test_sqlite_default(self):
        self.assertEqual(config_for()["ENGINE"], "django.db.backends.sqlite3")

    def test_clean_leaves_sqlite_alone(self):
        self.assertEqual(clean_database_url("sqlite:////tmp/x.db"), "sqlite:////tmp/x.db")


class DatabaseDownTest(TestCase):
    def test_api_returns_503_when_database_down(self):
        with mock.patch("jobs.views.CategoryViewSet.list",
                        side_effect=OperationalError('could not translate host name "ss" to address')):
            r = self.client.get("/api/categories/")
        self.assertEqual(r.status_code, 503)
