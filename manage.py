#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import os
import sys

# The app logs emoji/Cyrillic to stdout (middleware, agent.py). On a Windows
# console (cp1251) that raises UnicodeEncodeError and 500s every request, so
# force UTF-8 I/O. No-op where the stream is already UTF-8 (Linux/Docker).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main():
    """Run administrative tasks."""
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'med_insight.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
