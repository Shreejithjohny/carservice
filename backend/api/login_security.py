"""
Password lockout, shared by the website's sign-in, the change-password form and the Django admin
site: five wrong passwords in a row lock the account for 15 minutes.
"""
from datetime import timedelta

from django.contrib.auth.backends import ModelBackend
from django.db import transaction
from django.utils import timezone

from .audit import audit
from .models import User

MAX_PASSWORD_ATTEMPTS = 5
PASSWORD_LOCK_MINUTES = 15


def is_locked(user) -> bool:
    return bool(user.password_locked_until and user.password_locked_until > timezone.now())


def record_wrong_password(user) -> None:
    """Counts a wrong password on the locked row, so parallel guesses can't slip past the limit."""
    with transaction.atomic():
        row = User.objects.select_for_update().only("password_attempts", "password_locked_until").get(pk=user.pk)
        row.password_attempts += 1
        if row.password_attempts >= MAX_PASSWORD_ATTEMPTS:
            row.password_attempts = 0
            row.password_locked_until = timezone.now() + timedelta(minutes=PASSWORD_LOCK_MINUTES)
            audit("signin.locked", target=f"user:{user.pk}")
        row.save(update_fields=["password_attempts", "password_locked_until"])
    user.password_attempts, user.password_locked_until = row.password_attempts, row.password_locked_until


def clear_wrong_passwords(user) -> None:
    user.password_attempts = 0
    user.password_locked_until = None
    user.save(update_fields=["password_attempts", "password_locked_until"])


class LockoutBackend(ModelBackend):
    """The Django admin site signs in through this, so the lockout covers it too."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        email = username or kwargs.get(User.USERNAME_FIELD)
        if not email or password is None:
            return None
        account = User.objects.filter(email=email).first()
        if account and is_locked(account):
            User().set_password(password)  # answer as slowly as a normal attempt
            return None
        user = super().authenticate(request, username=email, password=password)
        if user:
            clear_wrong_passwords(user)
        elif account:
            record_wrong_password(account)
        return user
