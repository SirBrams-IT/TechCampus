from django.db import DatabaseError


def sb_globals(request):
    """Small bits the signed-in shell needs on every page."""
    ctx = {"SB_BRAND": "SirBrams Tech Virtual Campus"}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        try:
            from django.utils import timezone
            from datetime import timedelta
            now = timezone.now()
            if not user.last_seen or (now - user.last_seen) > timedelta(seconds=30):
                from TechApp.models import User
                User.objects.filter(pk=user.pk).update(last_seen=now)
                user.last_seen = now
        except DatabaseError:
            pass
    if user is not None and user.is_authenticated and getattr(user, "role", "") in ("mentor", "admin"):
        try:
            from TechApp.models import Contact
            ctx["messages_count"] = Contact.objects.count()
        except DatabaseError:
            pass
    return ctx
