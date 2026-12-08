from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.contrib.auth import get_user_model

User = get_user_model()


class CustomSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        """Auto-link a Google account to an existing user with the same email."""
        if sociallogin.is_existing:
            return

        email = sociallogin.account.extra_data.get("email")
        if not email:
            return

        user = User.objects.filter(email__iexact=email).first()
        if user:
            sociallogin.connect(request, user)

    def populate_user(self, request, sociallogin, data):
        """Pre-fill what Google tells us; the rest is collected on /complete-profile/."""
        user = super().populate_user(request, sociallogin, data)
        extra = sociallogin.account.extra_data or {}
        full = (extra.get("name") or " ".join(filter(None, [data.get("first_name"), data.get("last_name")]))).strip()
        user.name = full[:100] or None
        user.email_verified = True  # Google has already verified this address
        return user
