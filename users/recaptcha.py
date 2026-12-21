import logging
from functools import lru_cache

from django.conf import settings
from google.cloud import recaptchaenterprise_v1

logger = logging.getLogger(__name__)

# Name of the hidden input filled in by frontend/src/components/recaptcha.js
TOKEN_FIELD = "g-recaptcha-response"


@lru_cache(maxsize=1)
def _client():
    return recaptchaenterprise_v1.RecaptchaEnterpriseServiceClient()


def verify_recaptcha(request, action):
    """Return True if the reCAPTCHA token posted with ``request`` is valid.

    ``action`` must match the ``data-recaptcha-action`` of the submit button.
    Verification is skipped (returns True) when RECAPTCHA_PROJECT_ID is not
    configured, so local development and tests work without Google credentials.
    Any error talking to Google is treated as a failed check.
    """
    if not settings.RECAPTCHA_PROJECT_ID:
        return True

    token = request.POST.get(TOKEN_FIELD, "")
    if not token:
        return False

    event = recaptchaenterprise_v1.Event(
        site_key=settings.RECAPTCHA_SITE_KEY,
        token=token,
        expected_action=action,
        # nginx sets X-Real-IP; REMOTE_ADDR is the proxy itself in production.
        user_ip_address=request.META.get("HTTP_X_REAL_IP")
        or request.META.get("REMOTE_ADDR", ""),
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
    )
    try:
        response = _client().create_assessment(
            recaptchaenterprise_v1.CreateAssessmentRequest(
                parent=f"projects/{settings.RECAPTCHA_PROJECT_ID}",
                assessment=recaptchaenterprise_v1.Assessment(event=event),
            )
        )
    except Exception:
        logger.exception("reCAPTCHA assessment request failed")
        return False

    properties = response.token_properties
    if not properties.valid:
        logger.warning("reCAPTCHA token invalid: %s", properties.invalid_reason.name)
        return False

    if properties.action != action:
        logger.warning(
            "reCAPTCHA action mismatch: expected %s, got %s", action, properties.action
        )
        return False

    score = response.risk_analysis.score
    if score < settings.RECAPTCHA_MIN_SCORE:
        logger.warning(
            "reCAPTCHA score %.1f below threshold for %s (reasons: %s)",
            score,
            action,
            [reason.name for reason in response.risk_analysis.reasons],
        )
        return False

    return True
