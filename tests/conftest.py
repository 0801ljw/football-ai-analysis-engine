import os

# Web-mode write routes require a token (P0-1); tests use the system token.
os.environ.setdefault("WC_API_TOKEN", "test-system-token")
TEST_HEADERS = {"X-API-Token": os.environ["WC_API_TOKEN"]}
