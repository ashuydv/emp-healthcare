import logging
import sys

import structlog

# Field names that must never be logged in plaintext, even in this demo
# using synthetic sandbox data — code as if the data were real PHI. Any of
# these keys passed into a structlog event get redacted by the processor
# below instead of relying on every call site to remember not to log them.
_PHI_SHAPED_FIELDS = {
    "patient_name",
    "given_name",
    "family_name",
    "birth_date",
    "date_of_birth",
    "address",
    "phone",
    "email",
    "ssn",
    "mrn",
}


def _redact_phi_fields(_logger, _method_name, event_dict):
    for key in list(event_dict.keys()):
        if key.lower() in _PHI_SHAPED_FIELDS:
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(environment: str) -> None:
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=logging.INFO,
    )

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _redact_phi_fields,
        structlog.processors.StackInfoRenderer(),
    ]

    renderer = (
        structlog.dev.ConsoleRenderer()
        if environment == "development"
        else structlog.processors.JSONRenderer()
    )

    structlog.configure(
        processors=shared_processors + [renderer],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str):
    return structlog.get_logger(name)
