"""Payment orchestration: create a payment, ask a provider to start it, and
(idempotently) turn a confirmed payment into an enrolment."""
import logging
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from TechApp.models import Enrollment, Payment
from . import get_provider

logger = logging.getLogger(__name__)
ACTIVE = ("paid", "paid_pending_approval", "approved")


def new_reference():
    return "SB" + uuid.uuid4().hex[:18].upper()


def start_payment(student, course, provider_key, phone="", request=None):
    """Create a Payment and ask the gateway to start it. Returns (payment, InitResult)."""
    provider = get_provider(provider_key)
    if not provider or not provider.configured():
        return None, None
    payment = Payment.objects.create(
        student=student, course=course, provider=provider.key, reference=new_reference(),
        amount=course.amount, currency=provider.currency(), phone=(phone or "").strip(),
    )
    result = provider.initiate(payment, request)
    if result.ok:
        payment.provider_reference = result.provider_reference or payment.provider_reference
        payment.raw = {**payment.raw, "init": result.raw}
        payment.save(update_fields=["provider_reference", "raw", "updated_at"])
    else:
        payment.status = "failed"
        payment.failure_reason = result.message[:255]
        payment.save(update_fields=["status", "failure_reason", "updated_at"])
    return payment, result


@transaction.atomic
def finalize(payment_id, result):
    """Apply a provider result to a payment. Safe to call many times (webhook + poll + return)."""
    payment = Payment.objects.select_for_update().select_related("student", "course", "course__mentor").get(pk=payment_id)
    if payment.status == "succeeded" or result is None or result.status == "pending":
        return payment

    if result.status == "succeeded":
        # Never trust a success that doesn't cover the price.
        if result.amount is not None and Decimal(result.amount) < Decimal(payment.amount):
            payment.status = "failed"
            payment.failure_reason = "Amount paid was less than the course fee."
            payment.raw = {**payment.raw, "result": result.raw}
            payment.save()
            logger.warning("Underpayment on %s: %s < %s", payment.reference, result.amount, payment.amount)
            return payment
        student, course = payment.student, payment.course
        enrollment, _ = Enrollment.objects.get_or_create(
            student=student, course=course,
            defaults={
                "mentor_name": getattr(course.mentor, "name", "") or getattr(course.mentor, "username", ""),
                "student_name": student.name or student.username,
                "course_title": course.title, "course_code": course.code or "",
                "amount": payment.amount, "duration": course.duration,
            },
        )
        enrollment.amount = payment.amount
        enrollment.transaction_code = result.receipt or payment.receipt or payment.reference
        if payment.provider == "mpesa":
            enrollment.checkout_request_id = payment.provider_reference
        if enrollment.status != "approved":
            enrollment.status = "approved" if settings.PAYMENTS_AUTO_APPROVE else "paid_pending_approval"
        enrollment.save()
        payment.status = "succeeded"
        payment.enrollment = enrollment
        payment.paid_at = timezone.now()
        payment.receipt = result.receipt or payment.receipt
        payment.method = result.method or payment.method
        payment.failure_reason = ""
        payment.raw = {**payment.raw, "result": result.raw}
        payment.save()
        transaction.on_commit(lambda: _notify(payment.pk))
    else:
        payment.status = "cancelled" if result.status == "cancelled" else "failed"
        payment.failure_reason = (result.message or "Payment was not completed.")[:255]
        payment.raw = {**payment.raw, "result": result.raw}
        payment.save()
    return payment


def sync(payment):
    """Ask the gateway for the truth (used by polling and return URLs)."""
    if payment.status != "pending":
        return payment
    provider = get_provider(payment.provider)
    if not provider:
        return payment
    return finalize(payment.pk, provider.verify(payment))


def _notify(payment_id):
    try:
        p = Payment.objects.select_related("student", "course", "course__mentor").get(pk=payment_id)
        student, course = p.student, p.course
        approve_note = "You can start learning now." if settings.PAYMENTS_AUTO_APPROVE else "Your mentor will approve your enrolment shortly."
        if student.email:
            send_mail(
                f"Payment received - {course.title}",
                f"Hello {student.name or student.username},\n\nWe received KES {p.amount} for '{course.title}' "
                f"(receipt {p.receipt or p.reference}). {approve_note}\n\nSirBrams Tech Virtual Campus",
                settings.DEFAULT_FROM_EMAIL, [student.email], fail_silently=True,
            )
        mentor = course.mentor
        if getattr(mentor, "email", None) and not settings.PAYMENTS_AUTO_APPROVE:
            send_mail(
                f"New paid enrolment - {course.title}",
                f"{student.name or student.username} paid KES {p.amount} for '{course.title}' "
                f"(receipt {p.receipt or p.reference}). Please review it in Enrolments & payments.\n\nSirBrams Tech Virtual Campus",
                settings.DEFAULT_FROM_EMAIL, [mentor.email], fail_silently=True,
            )
    except Exception:
        logger.exception("payment notification failed")
