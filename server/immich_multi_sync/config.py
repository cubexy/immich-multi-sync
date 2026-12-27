import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "data"))
WEB_DIR = Path(os.environ.get("WEB_DIR", "../web/build/client"))
SECRET_KEY = os.environ.get("SECRET_KEY")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
