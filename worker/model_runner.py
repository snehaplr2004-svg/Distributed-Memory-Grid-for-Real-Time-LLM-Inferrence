import os
from functools import lru_cache
class ModelRunner:
    def __init__(self):
        self.backend=os.getenv("MODEL_BACKEND","mock").lower()
        self.model_id=os.getenv("MODEL_ID","sshleifer/tiny-gpt2")
        self.device=os.getenv("DEVICE","cpu")
        self._model=None
        self._tokenizer=None