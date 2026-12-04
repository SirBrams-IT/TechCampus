"""Multi-gateway payments. Daraja (M-Pesa) stays the default; Paystack and
Flutterwave appear automatically once their keys are set in the environment."""
from .base import InitResult, PaymentProvider, VerifyResult  # noqa: F401
from .flutterwave import FlutterwaveProvider
from .mpesa import MpesaProvider
from .paystack import PaystackProvider

_REGISTRY = {p.key: p for p in (MpesaProvider(), PaystackProvider(), FlutterwaveProvider())}


def get_provider(key):
    return _REGISTRY.get(key)


def enabled_providers():
    """Providers that are configured, M-Pesa first."""
    return [p for p in _REGISTRY.values() if p.configured()]
