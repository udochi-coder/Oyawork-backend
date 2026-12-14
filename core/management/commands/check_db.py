from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from OyaWork.db_config import describe


class Command(BaseCommand):
    help = "Show which database the API is configured for (password hidden) and try to connect."

    def handle(self, *args, **options):
        for key, value in describe(settings.DATABASES["default"]).items():
            self.stdout.write(f"{key:>13}: {value}")
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception as exc:
            raise CommandError(f"Could not connect: {type(exc).__name__}: {exc}")
        self.stdout.write(self.style.SUCCESS("Connected OK"))
