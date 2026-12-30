"""
The limit on password guessing: after MAX_FAILURES wrong passwords in a row, a
user name is locked for LOCKED_FOR (D-084). Every password check goes through
LimitedBackend, so the desk and /admin/ share one count (D-085).
"""

from datetime import timedelta

from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F
from django.utils import timezone

from .models import SignInAttempts

MAX_FAILURES = 5
LOCKED_FOR = timedelta(minutes=15)
LOCKED_MESSAGE = (
    "Too many wrong passwords for this user name. "
    f"Wait {LOCKED_FOR.seconds // 60} minutes and try again, or ask an administrator to unlock it."
)


def _key(username):
    # Capitals must not give extra tries (D-086).
    return username.strip().lower()[:150]


def is_locked(username) -> bool:
    return SignInAttempts.objects.filter(username=_key(username), locked_until__gt=timezone.now()).exists()


def _take_a_try(username) -> bool:
    """
    Count a try before the password is checked, so that tries sent together
    cannot all get in under the limit. False if the name has none left.
    """
    now = timezone.now()
    SignInAttempts.objects.get_or_create(username=_key(username))
    record = SignInAttempts.objects.filter(username=_key(username))
    record.filter(locked_until__lte=now).update(failures=0, locked_until=None)
    record.update(failures=F("failures") + 1)
    failures = record.values_list("failures", flat=True).get()
    if failures >= MAX_FAILURES:
        # Only where no lock is running, so trying again does not extend it.
        record.filter(locked_until__isnull=True).update(locked_until=now + LOCKED_FOR)
    return failures <= MAX_FAILURES


class LimitedBackend(ModelBackend):
    """Django's usual password check, refused once a user name is locked."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        if not _take_a_try(username):
            raise PermissionDenied
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None:
            SignInAttempts.objects.filter(username=_key(username)).delete()
        return user


class _SaysWhenLocked:
    """A sign-in form that says a name is locked, not that the password is wrong (D-087)."""

    locked = False

    def clean(self):
        try:
            return super().clean()
        except ValidationError:
            if is_locked(self.cleaned_data.get("username", "")):
                self.locked = True
                raise ValidationError(LOCKED_MESSAGE, code="locked") from None
            raise


class DeskSignInForm(_SaysWhenLocked, AuthenticationForm):
    pass


class AdminSignInForm(_SaysWhenLocked, AdminAuthenticationForm):
    pass
