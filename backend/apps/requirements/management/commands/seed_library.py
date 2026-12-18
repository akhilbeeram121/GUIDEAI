from django.core.management.base import BaseCommand

from apps.requirements.services import SEED_PATH, load_library


class Command(BaseCommand):
    help = "Load or update the reviewed requirements library from the seed JSON file (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--path", default=str(SEED_PATH), help="Path to a library JSON file.")

    def handle(self, *args, **options):
        from pathlib import Path

        created, updated = load_library(Path(options["path"]))
        self.stdout.write(self.style.SUCCESS(f"Requirements library loaded: {created} created, {updated} updated."))
