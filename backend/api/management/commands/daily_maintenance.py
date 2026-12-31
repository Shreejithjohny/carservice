from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from api.models import AuditEvent, DriverLocation, IdempotencyKey, RevokedSession
from api.querysets import CLOSED_STATUSES
from api.reminder_service import send_service_reminders


class Command(BaseCommand):
    help = "Run once a day (cron): sends service reminders and removes expired technical records. Safe to run twice."

    def add_arguments(self, parser):
        parser.add_argument("--no-reminders", action="store_true", help="only clean up")
        parser.add_argument("--audit-days", type=int, default=365, help="keep audit events this long (default 365)")
        parser.add_argument(
            "--delete-gps-after-days", type=int, default=0,
            help="also delete the GPS trail of finished bookings after this many days (default: keep everything)",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        jobs = [
            ("expired sessions", RevokedSession.objects.filter(expires_at__lt=now)),
            ("used idempotency keys", IdempotencyKey.objects.filter(created_at__lt=now - timedelta(days=1))),
            ("old audit events", AuditEvent.objects.filter(created_at__lt=now - timedelta(days=options["audit_days"]))),
        ]
        if options["delete_gps_after_days"] > 0:
            before = now - timedelta(days=options["delete_gps_after_days"])
            jobs.append(("GPS points", DriverLocation.objects.filter(booking__status__in=CLOSED_STATUSES, timestamp__lt=before)))
        for name, rows in jobs:
            self.stdout.write(f"Removed {self.delete_in_batches(rows)} {name}.")
        call_command("clearsessions")
        if not options["no_reminders"]:
            self.stdout.write(f"Sent {send_service_reminders(timezone.localdate())} service reminder(s).")

    @staticmethod
    def delete_in_batches(rows, size=5000):
        """Small steps, so the website never waits long for a locked table."""
        total = 0
        while ids := list(rows.order_by().values_list("pk", flat=True)[:size]):
            with transaction.atomic():
                total += rows.model.objects.filter(pk__in=ids).delete()[0]
        return total
