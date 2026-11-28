"""Shared by the publishers and the Telegram notice."""
import os, re

SECRET_PATTERNS = (
    (r"((?:access_token|refresh_token|client_secret|upload_id|key|token)=)[^&\s'\"]+", r"\1***"),
    (r"((?:Bearer|OAuth) )[\w.\-|]{20,}", r"\1***"),
    (r"ya29\.[\w.\-]+|1//[\w\-]{20,}|GOCSPX-[\w\-]+|EAA[A-Za-z0-9]{20,}", "***"),
    (r"\d{8,12}:[\w\-]{30,}", "***"),
)


def scrub(text):
    """Hide anything that looks like a key or token before it is shown anywhere."""
    for pattern, replacement in SECRET_PATTERNS:
        text = re.sub(pattern, replacement, str(text))
    return text


def report(**values):
    """Hand a publishing result to later workflow steps."""
    path = os.getenv("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        for key, value in values.items():
            f.write(f"{key}={' '.join(str(value).split())}\n")
