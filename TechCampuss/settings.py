import os
from pathlib import Path
from decouple import config
import environ
import cloudinary
import cloudinary.uploader
import cloudinary.api

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Environment setup
env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# Logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "root": {"handlers": ["console"], "level": "DEBUG"},
}

# 🔐 Secrets & API Keys
SECRET_KEY = config("SECRET_KEY")

GETOTP_BASE_URL = config("GETOTP_BASE_URL")
GETOTP_API_KEY = config("GETOTP_API_KEY")
GETOTP_AUTH_TOKEN = config("GETOTP_AUTH_TOKEN")

# 🚨 Security
DEBUG = config("DEBUG", default=False, cast=bool)
AUTH_USER_MODEL = "TechApp.User"

# Allow trusted hosts
USE_X_FORWARDED_HOST = True
ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
    "sirbrams-tech-campus.onrender.com",
    "techcampus-r82w.onrender.com",
]

# ✅ Force HTTPS in production (fixes Google OAuth mismatch)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG

# ✅ CSRF Trusted Origins
CSRF_TRUSTED_ORIGINS = [
    "https://sirbrams-tech-campus.onrender.com",
    "https://techcampus-r82w.onrender.com",
]

PORT = config("PORT", default="8000")

# 📦 Installed Apps
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "daphne",
    "django.contrib.staticfiles",
    "channels",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "TechApp",
    "chatbot",
    "ChatApp",
    "anymail",
    "cloudinary",
    "cloudinary_storage",
]

SITE_ID = 1

# Authentication redirects
LOGIN_REDIRECT_URL = "post_login_redirect"
LOGOUT_REDIRECT_URL = "login"

# ⚙️ Middleware
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    'csp.middleware.CSPMiddleware',
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "TechApp.middleware.redirect_admin_login.RedirectAdminLoginMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "TechApp.middleware.profile_required.ProfileRequiredMiddleware",  # must come after authentication
]

ROOT_URLCONF = "TechCampuss.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                'csp.context_processors.nonce',
                "TechApp.context_processors.sb_globals",
            ],
        },
    },
]

# 🧠 Cache (DB-based)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache_table",
    }
}

# 🌍 Channel Layers (Redis in production)
ENVIRONMENT = config("DJANGO_ENV", default="development")

if ENVIRONMENT == "production":
    REDIS_URL = config("REDIS_URL", default="")
    if not REDIS_URL:
        raise ValueError("REDIS_URL is required in production")
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        },
    }
else:
    CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }

# ⚙️ ASGI/WSGI
WSGI_APPLICATION = "TechCampuss.wsgi.application"
ASGI_APPLICATION = "TechCampuss.asgi.application"

# 🗃️ Database (PostgreSQL from Aiven)
DB_HOST = config("DB_HOST", default="localhost")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("DB_NAME"),
        "USER": config("DB_USER"),
        "PASSWORD": config("DB_PASSWORD"),
        "HOST": DB_HOST,
        "PORT": config("DB_PORT", default="5432"),
        "OPTIONS": {} if DB_HOST in ("localhost", "127.0.0.1") else {"sslmode": "require"},
    }
}

# 🔑 Password Validation
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# 🤖 Chatbot API Key
GEMINI_API_KEY = config("GEMINI_API_KEY")

# 🌐 Google OAuth2
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": config("GOOGLE_CLIENT_ID"),
            "secret": config("GOOGLE_CLIENT_SECRET"),
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {
            "access_type": "online",
            "prompt": "select_account",
        },
    }
}

SOCIALACCOUNT_ADAPTER = "TechApp.adapters.CustomSocialAccountAdapter"

# redirect_uri_mismatch fix: allauth builds the Google callback URL with this
# protocol (its default is "http"), even when the site is served over HTTPS
# behind Render's proxy. Google then sees http://.../accounts/google/login/callback/
# which is not a registered redirect URI. Use https everywhere except local dev.
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "http" if DEBUG else "https"

# Recommended allauth settings
ACCOUNT_EMAIL_REQUIRED = True
ACCOUNT_USERNAME_REQUIRED = True
ACCOUNT_UNIQUE_EMAIL = True
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True   # "Continue with Google" goes straight to Google (no extra confirm page)
SOCIALACCOUNT_EMAIL_REQUIRED = True
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"

# 🌍 Internationalization
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
NAIROBI_TIMEZONE = "Africa/Nairobi"
USE_TZ = True

# ☁️ Cloudinary Storage Configuration
CLOUDINARY_STORAGE = {
    "CLOUD_NAME": config("CLOUDINARY_CLOUD_NAME"),
    "API_KEY": config("CLOUDINARY_API_KEY"),
    "API_SECRET": config("CLOUDINARY_API_SECRET"),
}

cloudinary.config(
    cloud_name=CLOUDINARY_STORAGE["CLOUD_NAME"],
    api_key=CLOUDINARY_STORAGE["API_KEY"],
    api_secret=CLOUDINARY_STORAGE["API_SECRET"],
    secure=True,
)

# 🗂️ Static & Media
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

DEFAULT_FILE_STORAGE = "cloudinary_storage.storage.MediaCloudinaryStorage"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# File upload limits
FILE_UPLOAD_MAX_MEMORY_SIZE = 26214400  # 25MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 26214400  # 25MB
FILE_UPLOAD_PERMISSIONS = 0o644
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755

# 📧 Email (Brevo via HTTP API)
EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"

ANYMAIL = {
    "BREVO_API_KEY": config("BREVO_API_KEY"),
}

DEFAULT_FROM_EMAIL = "SirBrams Support <sirbramstechcampus1@gmail.com>"

# 💳 M-Pesa Config
MPESA_CONSUMER_KEY = config("MPESA_CONSUMER_KEY", default="")
MPESA_CONSUMER_SECRET = config("MPESA_CONSUMER_SECRET", default="")
MPESA_BUSINESS_SHORTCODE = config("MPESA_BUSINESS_SHORTCODE", default="174379")
MPESA_PASSKEY = config("MPESA_PASSKEY", default="bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919")

# ---------------------------------------------------------------- Payments
SITE_URL = config("SITE_URL", default="https://techcampus-r82w.onrender.com").rstrip("/")
MPESA_ENV = config("MPESA_ENV", default="sandbox")
MPESA_BASE_URL = "https://safaricom.co.ke" if MPESA_ENV == "production" else "https://sandbox.safaricom.co.ke"

PAYSTACK_SECRET_KEY = config("PAYSTACK_SECRET_KEY", default="")
PAYSTACK_CURRENCY = config("PAYSTACK_CURRENCY", default="KES")
FLUTTERWAVE_SECRET_KEY = config("FLUTTERWAVE_SECRET_KEY", default="")
FLUTTERWAVE_WEBHOOK_HASH = config("FLUTTERWAVE_WEBHOOK_HASH", default="")
FLUTTERWAVE_CURRENCY = config("FLUTTERWAVE_CURRENCY", default="KES")
FLUTTERWAVE_PAYMENT_OPTIONS = config("FLUTTERWAVE_PAYMENT_OPTIONS", default="")
PAYMENTS_AUTO_APPROVE = config("PAYMENTS_AUTO_APPROVE", default=False, cast=bool)

SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"


# --- Security Headers (HSTS & CSP) ---
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# Inline <script nonce="{{ request.csp_nonce }}"> blocks (login redirect, checkout, profile pages...)
# only run when the nonce is part of script-src.
try:
    from csp.constants import NONCE as CSP_NONCE   # django-csp >= 4.0
except ImportError:                                  # pragma: no cover
    CSP_NONCE = "<CSP_NONCE_SENTINEL>"

CONTENT_SECURITY_POLICY = {
    'DIRECTIVES': {
        'default-src': ("'self'",),
        'script-src': ("'self'", CSP_NONCE),
        'object-src': ("'none'",),
        'style-src': ("'self'", "'unsafe-inline'", 'https:'),
        'img-src': ("'self'", 'data:', 'https:'),
        'font-src': ("'self'", 'https:', 'data:'),
        'connect-src': ("'self'", 'https:'),
        'frame-ancestors': ("'self'",),
        'frame-src': ("'self'", 'https://www.youtube.com', 'https://youtube.com', 'https://youtube-nocookie.com'),
        'base-uri': ("'self'",),
        'form-action': ("'self'",),
    }
}
