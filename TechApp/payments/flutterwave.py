"""Flutterwave Standard: cards, M-Pesa, Airtel Money, bank transfer, USSD across Africa."""
import hmac
import json
import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.urls import reverse

from .base import InitResult, PaymentProvider, VerifyResult

logger = logging.getLogger(__name__)
API = "https://api.flutterwave.com/v3"


class FlutterwaveProvider(PaymentProvider):
    key = "flutterwave"
    label = "Flutterwave"
    blurb = "Cards, M-Pesa, Airtel Money and bank transfer, Africa-wide."
    icon = "bi-globe-europe-africa"
    methods = ("Card", "M-Pesa", "Airtel", "Bank")
    hosted = True

    def configured(self):
        return bool(settings.FLUTTERWAVE_SECRET_KEY)

    def currency(self):
        return settings.FLUTTERWAVE_CURRENCY

    def _h(self):
        return {"Authorization": f"Bearer {settings.FLUTTERWAVE_SECRET_KEY}", "Content-Type": "application/json"}

    def initiate(self, payment, request):
        st = payment.student
        body = {
            "tx_ref": payment.reference,
            "amount": str(payment.amount),
            "currency": self.currency(),
            "redirect_url": f"{settings.SITE_URL}{reverse('payment_return', args=['flutterwave'])}",
            "customer": {"email": st.email, "name": st.name or st.username, "phonenumber": payment.phone or (st.phone or "")},
            "customizations": {"title": "SirBrams Tech Virtual Campus", "description": payment.course.title[:80]},
            "meta": {"student_id": st.id, "course_id": payment.course_id},
        }
        if settings.FLUTTERWAVE_PAYMENT_OPTIONS:
            body["payment_options"] = settings.FLUTTERWAVE_PAYMENT_OPTIONS
        try:
            r = requests.post(f"{API}/payments", json=body, headers=self._h(), timeout=30)
            d = r.json()
        except Exception:
            logger.exception("Flutterwave init failed")
            return InitResult(False, "Could not reach Flutterwave. Please try again.")
        link = (d.get("data") or {}).get("link")
        if d.get("status") == "success" and link:
            return InitResult(True, "Redirecting to secure checkout…", redirect_url=link)
        logger.warning("Flutterwave init rejected: %s", d)
        return InitResult(False, d.get("message") or "Flutterwave could not start the payment.")

    def verify(self, payment):
        try:
            r = requests.get(f"{API}/transactions/verify_by_reference", params={"tx_ref": payment.reference},
                             headers=self._h(), timeout=30)
            d = r.json()
        except Exception:
            return VerifyResult("pending")
        data = d.get("data") or {}
        if d.get("status") != "success" or not data:
            return VerifyResult("pending")          # not found yet / still processing
        st = (data.get("status") or "").lower()
        if st == "successful":
            return VerifyResult("succeeded", receipt=str(data.get("flw_ref") or data.get("id") or ""),
                                amount=Decimal(str(data.get("amount", 0))), currency=data.get("currency", ""),
                                method=data.get("payment_type", ""), raw=data)
        if st in ("failed", "cancelled"):
            return VerifyResult("failed", message=data.get("processor_response") or "Payment failed.", raw=data)
        return VerifyResult("pending", raw=data)

    def parse_webhook(self, request):
        secret = settings.FLUTTERWAVE_WEBHOOK_HASH
        sent = request.headers.get("verif-hash", "")
        if not secret or not hmac.compare_digest(sent, secret):
            return None, None
        try:
            ev = json.loads(request.body.decode())
        except ValueError:
            return None, None
        ref = (ev.get("data") or {}).get("tx_ref") or (ev.get("txRef"))
        return ({"reference": ref}, None) if ref else (None, None)
