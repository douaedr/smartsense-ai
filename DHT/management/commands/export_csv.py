import csv
from pathlib import Path

from django.core.management.base import BaseCommand

from DHT.models import Dht11


class Command(BaseCommand):
    help = "Exporte toutes les mesures Dht11 dans un fichier CSV pour Google Colab."

    def add_arguments(self, parser):
        parser.add_argument("--output", default="export_dht11.csv")

    def handle(self, *args, **options):
        output = Path(options["output"])
        mesures = Dht11.objects.order_by("dt").values_list("id", "temp", "hum", "dt")

        nb = 0
        with output.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "temp", "hum", "dt"])
            for id_, temp, hum, dt in mesures:
                writer.writerow([id_, temp, hum, dt.isoformat() if dt else ""])
                nb += 1

        if nb == 0:
            self.stdout.write(self.style.WARNING("Aucune mesure dans la base."))
        else:
            self.stdout.write(self.style.SUCCESS(f"{nb} mesures exportees dans {output.resolve()}"))
