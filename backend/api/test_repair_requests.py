"""A repair request waits for the customer's answer, whatever else the mechanic does with the job."""
from api.models import BookingStatus, RepairRequest, RepairRequestStatus
from api.test_security import SecurityTestCase


class PendingRepairRequestTests(SecurityTestCase):
    def setUp(self):
        super().setUp()
        res = self.as_user(self.mechanic).post(
            "/api/repair-requests/",
            {"booking": self.booking.pk, "issue_title": "Brake pads", "description": "Worn", "additional_cost": 1800},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.repair = RepairRequest.objects.get(pk=res.data["id"])

    def set_status(self, user, status):
        return self.as_user(user).patch(f"/api/mechanic/jobs/{self.booking.pk}/status/", {"status": status}, format="json").status_code

    def answer(self, answer):
        return self.as_user(self.owner).post(f"/api/repair-requests/{self.repair.pk}/{answer}/", format="json").status_code

    def test_it_can_be_answered_after_the_job_moved_to_another_stage(self):
        self.assertEqual(self.set_status(self.mechanic, "Inspection"), 200)
        self.assertEqual(self.answer("approve"), 200)
        self.repair.refresh_from_db()
        self.assertEqual(self.repair.status, RepairRequestStatus.APPROVED)

    def test_the_car_is_not_ready_before_the_answer(self):
        self.assertEqual(self.set_status(self.mechanic, BookingStatus.READY_FOR_DELIVERY), 409)
        self.assertEqual(self.answer("reject"), 200)
        self.assertEqual(self.set_status(self.mechanic, BookingStatus.READY_FOR_DELIVERY), 200)

    def test_an_admin_can_still_finish_the_job(self):
        self.assertEqual(self.set_status(self.admin, BookingStatus.READY_FOR_DELIVERY), 200)
