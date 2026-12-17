
import os

MODEL_ID = os.getenv(
    "MODEL_ID",
    "sshleifer/tiny-gpt2"
)

MAX_NEW_TOKENS = int(
    os.getenv("MAX_NEW_TOKENS", "50")
)

TEMPERATURE = float(
    os.getenv("TEMPERATURE", "0.7")
)

DEVICE = os.getenv(
    "DEVICE",
    "auto"
)
