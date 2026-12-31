"""Keep document numbers, phone numbers and addresses out of log output."""

import logging
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Eight or more digits, possibly split by spaces, dots, hyphens or parentheses.
_NUMBER = re.compile(r"\+?\d(?:[ .\-()]{0,3}\d){7,}")


def redact(text: str) -> str:
    return _NUMBER.sub("[number]", _EMAIL.sub("[email]", text))


class RedactingFilter(logging.Filter):
    """Redacts the final message, including arguments such as request paths."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        if record.exc_info:  # tracebacks can quote provider data: keep only the type
            error = record.exc_info[1]
            record.msg += f" ({type(error).__name__})"
            record.exc_info = None
            record.exc_text = None
        return True
