"""Paystack: cards, mobile money (incl. M-Pesa where enabled on your account), bank transfer."""
import hashlib
import hmac
import json
import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.urls import reverse

from .base import InitResult, PaymentProvider, VerifyResult

logger = logging.getLogger(__name__)
API = "https://api.paystack.co"


class PaystackProvider(PaymentProvider):
    key = "paystack"
    label = "Card & mobile money"
    blurb = "Visa, Mastercard and mobile money through Paystack."
    icon = "bi-credit-card-2-front"
    methods = ("Visa", "Mastercard", "Mobile money")
    hosted = True

    def configured(self):
        return bool(settings.PAYSTACK_SECRET_KEY)

    def currency(self):
        return settings.PAYSTACK_CURRENCY

    def _h(self):
        return {"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}", "Content-Type": "application/json"}

    def initiate(self, payment, request):
        body = {
            "email": payment.student.email,
            "amount": int(payment.amount * 100),      # minor units
            "currency": self.currency(),
            "reference": payment.reference,
            "callback_url": f"{settings.SITE_URL}{reverse('payment_return', args=['paystack'])}",
            "metadata": {"student_id": payment.student_id, "course_id": payment.course_id, "course": payment.course.title},
        }
        try:
            r = requests.post(f"{API}/transaction/initialize", json=body, headers=self._h(), timeout=30)
            d = r.json()
        except Exception:
            logger.exception("Paystack init failed")
            return InitResult(False, "Could not reach Paystack. Please try again.")
        if d.get("status") and d.get("data", {}).get("authorization_url"):
            return InitResult(True, "Redirecting to secure checkout…", redirect_url=d["data"]["authorization_url"],
                              provider_reference=d["data"].get("access_code", ""))
        logger.warning("Paystack init rejected: %s", d)
        return InitResult(False, d.get("message") or "Paystack could not start the payment.")

    def verify(self, payment):
        try:
            r = requests.get(f"{API}/transaction/verify/{payment.reference}", headers=self._h(), timeout=30)
            d = r.json()
        except Exception:
            return VerifyResult("pending")
        data = d.get("data") or {}
        st = data.get("status")
        if not d.get("status") or not st:
            return VerifyResult("pending")
        if st == "success":
            return VerifyResult("succeeded", receipt=str(data.get("reference") or ""),
                                amount=Decimal(data.get("amount", 0)) / 100, currency=data.get("currency", ""),
                                method=data.get("channel", ""), raw=data)
        if st in ("failed", "reversed"):
            return VerifyResult("failed", message=data.get("gateway_response") or "Payment failed.", raw=data)
        return VerifyResult("pending", raw=data)      # abandoned / ongoing / pending

    def parse_webhook(self, request):
        sig = request.headers.get("x-paystack-signature", "")
        expected = hmac.new(settings.PAYSTACK_SECRET_KEY.encode(), request.body, hashlib.sha512).hexdigest()
        if not settings.PAYSTACK_SECRET_KEY or not hmac.compare_digest(sig, expected):
            return None, None
        try:
            ev = json.loads(request.body.decode())
        except ValueError:
            return None, None
        ref = (ev.get("data") or {}).get("reference")
        if not ref or not str(ev.get("event", "")).startswith("charge."):
            return None, None
        return {"reference": ref}, None       # server re-verifies with Paystack
