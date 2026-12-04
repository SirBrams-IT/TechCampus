from django.db import DatabaseError


def sb_globals(request):
    """Small bits the signed-in shell needs on every page."""
    ctx = {"SB_BRAND": "SirBrams Tech Virtual Campus"}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and getattr(user, "role", "") in ("mentor", "admin"):
        try:
            from TechApp.models import Contact
            ctx["messages_count"] = Contact.objects.count()
        except DatabaseError:
            pass
    return ctx
