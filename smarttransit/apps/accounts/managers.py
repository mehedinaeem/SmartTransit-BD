"""Email-based account creation and natural-key lookup."""
from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        # SmartTransit treats both parts of an email address case-insensitively.
        return super().normalize_email((email or "").strip()).lower()

    def get_by_natural_key(self, email):
        return self.get(email__iexact=self.normalize_email(email))

    async def aget_by_natural_key(self, email):
        return await self.aget(email__iexact=self.normalize_email(email))

    def create_user(self, email, password=None, **extra_fields):
        if not email or not email.strip():
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        # Uniqueness is enforced by the database as well as model/admin validation.
        user.full_clean(exclude=["password"], validate_unique=False, validate_constraints=False)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", self.model.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        if extra_fields["role"] != self.model.Role.ADMIN:
            raise ValueError("A superuser must have the ADMIN role.")
        for flag in ("is_staff", "is_superuser", "is_active"):
            if extra_fields[flag] is not True:
                raise ValueError(f"A superuser must have {flag}=True.")
        if not password:
            raise ValueError("A superuser must have a usable password.")
        return self.create_user(email, password, **extra_fields)
