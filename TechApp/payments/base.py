"""Provider contract for the multi-gateway payment layer.

To add a gateway: subclass PaymentProvider, implement configured / initiate /
verify / parse_webhook, then register it in payments/__init__.py.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional


@dataclass
class InitResult:
    ok: bool
    message: str = ""
    redirect_url: str = ""          # hosted-checkout gateways: send the buyer here
    provider_reference: str = ""    # gateway's own id (e.g. Daraja CheckoutRequestID)
    pending: bool = False           # prompt-on-phone gateways: show the "waiting" screen
    raw: dict = field(default_factory=dict)


@dataclass
class VerifyResult:
    status: str                      # "succeeded" | "failed" | "pending" | "cancelled"
    receipt: str = ""
    amount: Optional[Decimal] = None
    currency: str = ""
    method: str = ""
    message: str = ""
    raw: dict = field(default_factory=dict)


class PaymentProvider:
    key = ""
    label = ""
    blurb = ""
    icon = "bi-credit-card"          # bootstrap-icons class
    logo = ""                        # optional static path
    methods = ()                     # shown as small chips on checkout
    needs_phone = False
    hosted = True                    # True = redirect to gateway page

    def configured(self) -> bool:
        raise NotImplementedError

    def currency(self) -> str:
        return "KES"

    def initiate(self, payment, request) -> InitResult:
        raise NotImplementedError

    def verify(self, payment) -> VerifyResult:
        raise NotImplementedError

    def parse_webhook(self, request):
        """Validate an incoming webhook. Return (lookup, VerifyResult|None).

        lookup is a dict such as {"reference": "..."} or {"provider_reference": "..."};
        return (None, None) when the request is invalid / ignorable.
        """
        raise NotImplementedError

    # Providers whose callback body is the source of truth (Daraja) set this False;
    # for the rest the server re-verifies with the gateway instead of trusting the webhook.
    trust_webhook_body = False
