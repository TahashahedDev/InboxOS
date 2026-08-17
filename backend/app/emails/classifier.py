"""
Heuristic email classifier — derives smart categories from sender and subject.
Uses ILIKE SQL patterns so classification happens in the DB with no extra columns.
"""

from __future__ import annotations

from sqlalchemy import or_

from app.emails.models import Email

# ---------------------------------------------------------------------------
# Pattern definitions — order matters, first match wins in category resolution.
# These are PostgreSQL ILIKE patterns (% wildcards).
# ---------------------------------------------------------------------------

_JOBS_SENDER = [
    "%linkedin.com%",
    "%indeed.com%",
    "%naukri.com%",
    "%glassdoor.com%",
    "%monster.com%",
    "%instahyre.com%",
    "%hirist.com%",
    "%shine.com%",
    "%cutshort.io%",
    "%wellfound.com%",
    "%angelist.co%",
]

_JOBS_SUBJECT = [
    "%job alert%",
    "%job opportunity%",
    "%job opening%",
    "%we are hiring%",
    "%hiring%",
    "%recruiter%",
    "%interview%",
    "%new job%",
    "%career opportunity%",
]

_FINANCE_SENDER = [
    "%paypal.com%",
    "%stripe.com%",
    "%razorpay.com%",
    "%paytm.com%",
    "%phonepe.com%",
    "%sbi.co.in%",
    "%hdfcbank.com%",
    "%icicibank.com%",
    "%axisbank.com%",
    "%kotak.com%",
    "%fedbank.co.in%",
    "%indusind.com%",
]

_FINANCE_SUBJECT = [
    "% invoice%",
    "% receipt%",
    "%your payment%",
    "%transaction%",
    "%account statement%",
    "%credit card statement%",
    "%debit alert%",
    "%credit alert%",
    "%amount debited%",
    "%amount credited%",
    "%wire transfer%",
    "%bank transfer%",
    "%tax invoice%",
]

_TRAVEL_SENDER = [
    "%booking.com%",
    "%airbnb.com%",
    "%agoda.com%",
    "%makemytrip.com%",
    "%goibibo.com%",
    "%cleartrip.com%",
    "%yatra.com%",
    "%ixigo.com%",
    "%expedia.com%",
    "%hotels.com%",
    "%tripadviso%",
    "%indigo%",
    "%airindia%",
    "%spicejet.com%",
    "%vistara.com%",
]

_TRAVEL_SUBJECT = [
    "%booking confirmation%",
    "%reservation confirmation%",
    "%your flight%",
    "%flight booking%",
    "%hotel confirmation%",
    "%check-in%",
    "%check in%",
    "%itinerary%",
    "%travel confirmation%",
    "%trip confirmation%",
    "%boarding pass%",
]

_NEWSLETTER_SENDER = [
    "%substack.com%",
    "%mailchimp.com%",
    "%constantcontact.com%",
    "%sendgrid.net%",
    "%beehiiv.com%",
    "%convertkit.com%",
    "%newsletter%",
    "%digest%",
]

_NEWSLETTER_SUBJECT = [
    "%newsletter%",
    "%weekly digest%",
    "%daily digest%",
    "%weekly roundup%",
    "%issue #%",
    "%unsubscribe%",
    "%this week in%",
    "%edition%",
]


def _sender_or_subject_filter(sender_patterns: list[str], subject_patterns: list[str]):
    """Return a SQLAlchemy OR condition matching sender email OR subject."""
    conditions = [Email.sender_email.ilike(p) for p in sender_patterns]
    conditions += [Email.subject.ilike(p) for p in subject_patterns]
    return or_(*conditions)


def jobs_filter():
    return _sender_or_subject_filter(_JOBS_SENDER, _JOBS_SUBJECT)


def finance_filter():
    return _sender_or_subject_filter(_FINANCE_SENDER, _FINANCE_SUBJECT)


def travel_filter():
    return _sender_or_subject_filter(_TRAVEL_SENDER, _TRAVEL_SUBJECT)


def newsletter_filter():
    return _sender_or_subject_filter(_NEWSLETTER_SENDER, _NEWSLETTER_SUBJECT)


CATEGORY_FILTERS = {
    "jobs": jobs_filter,
    "finance": finance_filter,
    "travel": travel_filter,
    "newsletters": newsletter_filter,
}
