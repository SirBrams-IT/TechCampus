"""Checkout, return URLs, webhooks and status polling for every payment gateway."""
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from TechApp.models import Course, Enrollment, Payment, User
from TechApp.payments import enabled_providers, get_provider
from TechApp.payments import services

logger = logging.getLogger(__name__)


def _student_or_redirect(request, user_id):
    u = request.user
    if getattr(u, "role", "") != "student" or u.id != user_id:
        messages.error(request, "Access denied. Please sign in with your student account.")
        return None
    return u


def _wants_json(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")


@login_required(login_url="login")
def payment(request, user_id, course_id):
    """Checkout page: course summary + choose a payment method."""
    student = _student_or_redirect(request, user_id)
    if not student:
        return redirect("login")
    course = get_object_or_404(Course.objects.select_related("mentor"), id=course_id)
    enrollment = Enrollment.objects.filter(student=student, course=course).first()
    if enrollment and enrollment.status in services.ACTIVE:
        messages.info(request, f"You're already enrolled in {course.title}.")
        return redirect("mycourses", user_id=student.id)
    if enrollment and enrollment.status == "rejected":
        messages.error(request, "This enrolment was declined by the mentor. Please contact support.")
        return redirect("mycourses", user_id=student.id)
    pending = Payment.objects.filter(student=student, course=course, status="pending").order_by("-created_at").first()
    return render(request, "payment.html", {
        "studentinfo": student, "course": course, "user_id": student.id, "course_id": course.id,
        "providers": enabled_providers(), "pending_payment": pending,
        "default_phone": (student.phone or ""),
    })


@login_required(login_url="login")
@require_POST
def payment_start(request, user_id, course_id):
    student = _student_or_redirect(request, user_id)
    if not student:
        return JsonResponse({"error": "Not allowed."}, status=403) if _wants_json(request) else redirect("login")
    course = get_object_or_404(Course, id=course_id)
    key = request.POST.get("provider", "mpesa")

    def fail(msg, status=400):
        if _wants_json(request):
            return JsonResponse({"error": msg}, status=status)
        messages.error(request, msg)
        return redirect("payment", user_id=student.id, course_id=course.id)

    enrollment = Enrollment.objects.filter(student=student, course=course).first()
    if enrollment and enrollment.status in services.ACTIVE:
        return fail("You are already enrolled in this course.")
    if enrollment and enrollment.status == "rejected":
        return fail("This enrolment was declined by the mentor.")
    provider = get_provider(key)
    if not provider or not provider.configured():
        return fail("That payment method isn't available right now.")
    if not course.amount or course.amount <= 0:
        return fail("This course has no price set. Please contact the mentor.")

    payment_obj, result = services.start_payment(student, course, key, phone=request.POST.get("phone", ""), request=request)
    if not result.ok:
        return fail(result.message or "Payment could not be started.")
    status_url = reverse("payment_status", kwargs={"user_id": student.id, "course_id": course.id}) + f"?ref={payment_obj.reference}"
    target = result.redirect_url or status_url
    if _wants_json(request):
        return JsonResponse({"success": result.message, "reference": payment_obj.reference, "redirect_url": target,
                             "external": bool(result.redirect_url)})
    return redirect(target)


# Legacy URL name kept: the old "stk" endpoint now starts an M-Pesa payment.
@login_required(login_url="login")
@require_POST
def stk(request, user_id, course_id):
    request.POST = request.POST.copy()
    request.POST["provider"] = "mpesa"
    return payment_start(request, user_id, course_id)


@login_required(login_url="login")
def payment_status(request, user_id, course_id):
    student = _student_or_redirect(request, user_id)
    if not student:
        return redirect("login")
    course = get_object_or_404(Course, id=course_id)
    ref = request.GET.get("ref")
    qs = Payment.objects.filter(student=student, course=course)
    pay = qs.filter(reference=ref).first() if ref else qs.first()
    if not pay:
        messages.info(request, "No payment found for this course yet.")
        return redirect("payment", user_id=student.id, course_id=course.id)
    return render(request, "payment_status.html", {
        "studentinfo": student, "user_id": student.id, "course": course, "course_id": course.id, "payment": pay,
        "provider": get_provider(pay.provider),
    })


def _status_payload(pay):
    done = pay.status == "succeeded"
    enr = pay.enrollment
    return {
        "status": pay.status,                 # pending | succeeded | failed | cancelled
        "message": pay.failure_reason,
        "receipt": pay.receipt,
        "approved": bool(enr and enr.status == "approved"),
        "enrollment_id": enr.id if enr else None,
        "redirect_url": reverse("mycourses", kwargs={"user_id": pay.student_id}) if done else "",
    }


@login_required(login_url="login")
def payment_poll(request, reference):
    pay = get_object_or_404(Payment, reference=reference, student=request.user)
    if pay.status == "pending":
        # Give the webhook a head start, then ask the gateway directly.
        from django.utils import timezone
        if (timezone.now() - pay.created_at).total_seconds() >= 12 or get_provider(pay.provider).hosted:
            pay = services.sync(pay)
    return JsonResponse(_status_payload(pay))



@login_required(login_url="login")
@require_POST
def payment_cancel(request, reference):
    pay = get_object_or_404(Payment, reference=reference, student=request.user)
    if pay.status == "pending":
        pay.status = "cancelled"
        pay.failure_reason = "Payment cancelled by user."
        pay.save(update_fields=["status", "failure_reason"])
    return JsonResponse(_status_payload(pay)) if _wants_json(request) else redirect("payment", user_id=pay.student_id, course_id=pay.course_id)

# Legacy endpoint (old JS polled this with a checkout id). Accepts either our reference or the Daraja id.
@login_required(login_url="login")
def check_payment_status(request, user_id, course_id, checkout_id):
    if request.user.id != user_id:
        return JsonResponse({"status": "error"}, status=403)
    pay = Payment.objects.filter(student=request.user, course_id=course_id).filter(
        reference=checkout_id).first() or Payment.objects.filter(
        student=request.user, course_id=course_id, provider_reference=checkout_id).first()
    if not pay:
        return JsonResponse({"status": "pending"})
    pay = services.sync(pay)
    d = _status_payload(pay)
    d["status"] = "success" if pay.status == "succeeded" else d["status"]
    return JsonResponse(d)


@login_required(login_url="login")
def payment_return(request, provider):
    """Buyer lands here after a hosted checkout (Paystack / Flutterwave)."""
    ref = request.GET.get("reference") or request.GET.get("trxref") or request.GET.get("tx_ref")
    pay = Payment.objects.filter(reference=ref, student=request.user, provider=provider).first() if ref else None
    if not pay:
        messages.error(request, "We couldn't find that payment.")
        return redirect("student_dashboard")
    services.sync(pay)
    return redirect(reverse("payment_status", kwargs={"user_id": pay.student_id, "course_id": pay.course_id}) + f"?ref={pay.reference}")


@csrf_exempt
@require_POST
def payment_webhook(request, provider):
    prov = get_provider(provider)
    if not prov or not prov.configured():
        return HttpResponse(status=404)
    lookup, result = prov.parse_webhook(request)
    if not lookup:
        return HttpResponse(status=400)
    pay = Payment.objects.filter(provider=provider, **lookup).first()
    if pay:
        try:
            services.finalize(pay.pk, result) if (result and prov.trust_webhook_body) else services.sync(pay)
        except Exception:
            logger.exception("webhook processing failed for %s", pay.reference)
            return HttpResponse(status=500)       # gateway will retry
    return HttpResponse("ok")


@csrf_exempt
def mpesa_callback(request):
    """Daraja callback (URL kept from the original app)."""
    prov = get_provider("mpesa")
    try:
        lookup, result = prov.parse_webhook(request)
        pay = Payment.objects.filter(provider="mpesa", **lookup).first() if lookup else None
        if pay and result:
            services.finalize(pay.pk, result)
        elif lookup:
            logger.warning("M-Pesa callback for unknown CheckoutRequestID %s", lookup)
    except Exception:
        logger.exception("M-Pesa callback error")
    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
