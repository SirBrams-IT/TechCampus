"""Send signed-in users with an incomplete profile to /complete-profile/ before anything else."""
from django.shortcuts import redirect
from django.urls import reverse

from TechApp.forms import profile_is_complete

EXEMPT_PREFIXES = (
    "/static/", "/media/", "/accounts/", "/admin/", "/logout/", "/complete-profile/",
    "/manifest.json", "/service-worker.js", "/offline/",
)


class ProfileRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and not user.is_superuser
            and not request.path.startswith(EXEMPT_PREFIXES)
            and not profile_is_complete(user)
        ):
            if request.headers.get("x-requested-with") == "XMLHttpRequest" or request.path.startswith(("/chatbot/", "/ws/")):
                from django.http import JsonResponse
                return JsonResponse({"error": "profile_incomplete", "redirect": reverse("complete_profile")}, status=403)
            return redirect("complete_profile")
        return self.get_response(request)
