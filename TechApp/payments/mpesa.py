"""M-Pesa Daraja (STK push) provider. Behaviour kept from the original flow:
same credentials, same STK request, same callback payload."""
import logging
import re
from decimal import Decimal
from math import ceil

import requests
from django.conf import settings

from TechApp.credentials import LipanaMpesaPpassword, MpesaAccessToken
from .base import InitResult, PaymentProvider, VerifyResult

logger = logging.getLogger(__name__)


def normalize_phone(raw: str) -> str:
    """Accepts the ways Kenyans really type a number and returns 2547XXXXXXXX / 2541XXXXXXXX ('' if invalid).

    0712345678, 0712 345 678, 0112-345-678, 712345678, +254712345678, 254712345678,
    00254712345678, +254 0712 345 678 (country code *and* the leading zero).
    """
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("00"):                        # 00254... international prefix
        digits = digits[2:]
    if digits.startswith("2540") and len(digits) == 13:  # 254 + 0712345678
        digits = "254" + digits[4:]
    elif digits.startswith("0") and len(digits) == 10:   # 0712345678
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "71":         # 712345678
        digits = "254" + digits
    return digits if re.fullmatch(r"254[17]\d{8}", digits) else ""


class MpesaProvider(PaymentProvider):
    key = "mpesa"
    label = "M-Pesa"
    blurb = "Get a prompt on your phone and enter your PIN."
    icon = "bi-phone"
    logo = "assets/img/mpesa.png"
    methods = ("STK push",)
    needs_phone = True
    hosted = False
    trust_webhook_body = True

    def configured(self):
        return bool(settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET)

    def initiate(self, payment, request):
        phone = normalize_phone(payment.phone)
        if not phone:
            return InitResult(False, "Enter a valid Safaricom number, e.g. 0712 345 678.")
        token = MpesaAccessToken.get_access_token()
        if not token:
            return InitResult(False, "M-Pesa is unavailable right now. Please try again shortly or use another method.")
        pw = LipanaMpesaPpassword.get_password()
        if not pw:
            return InitResult(False, "Could not prepare the M-Pesa request. Please try again.")
        student, course = payment.student, payment.course
        body = {
            "BusinessShortCode": pw["business_shortcode"],
            "Password": pw["password"],
            "Timestamp": pw["timestamp"],
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int(ceil(payment.amount)),
            "PartyA": phone,
            "PartyB": pw["business_shortcode"],
            "PhoneNumber": phone,
            "CallBackURL": f"{settings.SITE_URL}/pay/cb/",
            "AccountReference": (payment.reference)[:12],
            "TransactionDesc": f"{course.title}"[:13] or "Course fee",
        }
        try:
            r = requests.post(
                f"{settings.MPESA_BASE_URL}/mpesa/stkpush/v1/processrequest",
                json=body, headers={"Authorization": f"Bearer {token}"}, timeout=30,
            )
            data = r.json()
        except requests.exceptions.Timeout:
            return InitResult(False, "M-Pesa took too long to respond. Please try again.")
        except requests.exceptions.ConnectionError:
            return InitResult(False, "Network problem reaching M-Pesa. Please try again.")
        except ValueError:
            return InitResult(False, "Unexpected response from M-Pesa. Please try again.")
        except Exception:  # pragma: no cover
            logger.exception("STK push crashed")
            return InitResult(False, "Something went wrong starting the payment.")

        checkout_id = data.get("CheckoutRequestID")
        code = str(data.get("ResponseCode", ""))
        if checkout_id and code == "0":
            return InitResult(True, "Check your phone and enter your M-Pesa PIN.", provider_reference=checkout_id,
                              pending=True, raw={"MerchantRequestID": data.get("MerchantRequestID")})
        text = (data.get("errorMessage") or data.get("ResponseDescription") or data.get("CustomerMessage") or "").lower()
        logger.warning("STK push rejected: %s", data)
        if "insufficient" in text:
            msg = "Insufficient balance in your M-Pesa account."
        elif "callback" in text:
            msg = "M-Pesa could not reach our payment confirmation address. Please contact support."
        elif "phone" in text or "msisdn" in text or "party" in text:
            msg = "That phone number was not accepted. Use a Safaricom number such as 0712 345 678."
        elif "amount" in text:
            msg = "M-Pesa did not accept the course amount. Please contact support."
        elif "access token" in text or "authenticat" in text or "credentials" in text:
            msg = "M-Pesa is unavailable right now. Please try again shortly or use another method."
        else:
            msg = "M-Pesa could not start the payment. Please check your number and try again."
        return InitResult(False, msg, raw=data)

    def verify(self, payment):
        """STK Push Query: used as a safety net when the callback is late or lost."""
        if not payment.provider_reference:
            return VerifyResult("pending")
        token = MpesaAccessToken.get_access_token()
        pw = LipanaMpesaPpassword.get_password()
        if not token or not pw:
            return VerifyResult("pending")
        try:
            r = requests.post(
                f"{settings.MPESA_BASE_URL}/mpesa/stkpushquery/v1/query",
                json={"BusinessShortCode": pw["business_shortcode"], "Password": pw["password"],
                      "Timestamp": pw["timestamp"], "CheckoutRequestID": payment.provider_reference},
                headers={"Authorization": f"Bearer {token}"}, timeout=20,
            )
            d = r.json()
        except Exception:
            return VerifyResult("pending")
        if "ResultCode" not in d:        # e.g. "still being processed"
            return VerifyResult("pending")
        code = str(d.get("ResultCode"))
        if code == "0":
            return VerifyResult("succeeded", receipt="", amount=payment.amount, currency="KES", method="M-Pesa", raw=d)
        if code in ("1032",):
            return VerifyResult("cancelled", message="You cancelled the M-Pesa request.", raw=d)
        if code == "1037":
            return VerifyResult("failed", message="The M-Pesa prompt timed out. Please try again.", raw=d)
        if code == "1":
            return VerifyResult("failed", message="Insufficient M-Pesa balance.", raw=d)
        return VerifyResult("failed", message=d.get("ResultDesc") or "Payment was not completed.", raw=d)

    def parse_webhook(self, request):
        import json
        try:
            payload = json.loads(request.body.decode("utf-8"))
            cb = payload["Body"]["stkCallback"]
            checkout_id = cb["CheckoutRequestID"]
        except Exception:
            return None, None
        code = int(cb.get("ResultCode", 1))
        items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
        lookup = {"provider_reference": checkout_id}
        if code == 0:
            amt = items.get("Amount")
            return lookup, VerifyResult("succeeded", receipt=str(items.get("MpesaReceiptNumber") or ""),
                                        amount=Decimal(str(amt)) if amt is not None else None,
                                        currency="KES", method="M-Pesa", raw=cb)
        status = "cancelled" if code == 1032 else "failed"
        return lookup, VerifyResult(status, message=cb.get("ResultDesc", ""), raw=cb)
