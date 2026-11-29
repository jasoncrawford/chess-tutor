"""Vercel Python Function entrypoint."""

from CoachingServer.family_grounded import create_family_application
from CoachingServer.structured_logging import configure_application_logging


configure_application_logging(suppress_werkzeug=False)
app = create_family_application()
