"""Create demo accounts and sample reports for local development.

    python manage.py seed_demo

Demo logins (development only; the command refuses to run with DEBUG=False):
    reporter@demo.local  / rescue-demo-123   (verified reporter)
    rescuer@demo.local   / rescue-demo-123   (verified rescuer)
    admin@demo.local     / rescue-demo-123   (staff, can use /admin/)
"""

import io
import random

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from PIL import Image, ImageDraw

from accounts.models import User
from reports.images import process_photo
from reports.models import DogReport, ReportPhoto, ReportUpdate

DEMO_PASSWORD = "rescue-demo-123"

SAMPLES = [
    (
        14.5995,
        120.9842,
        "injured",
        "critical",
        "Limping brown aspin, front leg bleeding. Hiding under a parked jeep.",
        "Beside the church gate",
    ),
    (
        14.6091,
        120.9890,
        "trapped",
        "high",
        "Small dog stuck in a drainage canal, crying for hours.",
        "Canal behind the market",
    ),
    (
        14.5869,
        120.9760,
        "puppy_litter",
        "high",
        "Four puppies in a box left near the seawall. No mother around.",
        "Near the third bench",
    ),
    (
        14.6200,
        121.0010,
        "sick",
        "medium",
        "Skinny white dog with skin disease, eats from trash bins.",
        "Corner of the elementary school",
    ),
    (
        14.5750,
        121.0050,
        "stray",
        "low",
        "Friendly black stray with a red collar, seems healthy.",
        "Outside the 24h store",
    ),
    (
        14.6050,
        120.9700,
        "abandoned",
        "medium",
        "Senior dog tied to a post for two days, owner moved out.",
        "Blue apartment, ground floor",
    ),
]
COLORS = [(140, 90, 50), (200, 170, 120), (60, 50, 45), (230, 225, 215), (120, 70, 40), (170, 120, 80)]


def _demo_image(color, label):
    img = Image.new("RGB", (900, 700), (235, 230, 220))
    draw = ImageDraw.Draw(img)
    draw.ellipse((250, 200, 650, 520), fill=color)  # body
    draw.ellipse((560, 120, 760, 320), fill=color)  # head
    draw.text((30, 30), label, fill=(40, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return SimpleUploadedFile("demo.jpg", buf.getvalue(), content_type="image/jpeg")


class Command(BaseCommand):
    help = "Create demo users and sample dog reports (development only)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs with DEBUG=True.")

        with transaction.atomic():
            reporter = self._user("reporter@demo.local", "Rina", role=User.Role.REPORTER, phone="+639170000001")
            self._user(
                "rescuer@demo.local",
                "Marco",
                role=User.Role.RESCUER,
                organization="Barangay Paws",
                base_latitude=14.5995,
                base_longitude=120.9842,
            )
            self._user("admin@demo.local", "Admin", is_staff=True, is_superuser=True)

            if DogReport.objects.filter(reporter=reporter).exists():
                self.stdout.write("Sample reports already exist; skipping.")
                return

            for i, (lat, lng, condition, urgency, text, landmark) in enumerate(SAMPLES):
                report = DogReport.objects.create(
                    reporter=reporter,
                    description=text,
                    condition=condition,
                    urgency=urgency,
                    latitude=round(lat + random.uniform(-0.002, 0.002), 6),
                    longitude=round(lng + random.uniform(-0.002, 0.002), 6),
                    landmark=landmark,
                    location_accuracy_m=random.choice([8, 15, 30]),
                )
                main, thumb = process_photo(_demo_image(COLORS[i], f"Demo photo #{i + 1}"))
                photo = ReportPhoto(report=report, uploaded_by=reporter)
                photo.image.save(main.name, main, save=False)
                photo.thumbnail.save(thumb.name, thumb, save=False)
                photo.save()
                ReportUpdate.objects.create(report=report, author=reporter, status_to="open", note="Report created.")

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready. Log in as reporter@demo.local, rescuer@demo.local or admin@demo.local "
                f"(password: {DEMO_PASSWORD})."
            )
        )

    def _user(self, email, first_name, **fields):
        user, created = User.objects.get_or_create(email=email, defaults={"first_name": first_name, **fields})
        if created:
            user.email_verified = True
            user.set_password(DEMO_PASSWORD)
            user.save()
        return user
