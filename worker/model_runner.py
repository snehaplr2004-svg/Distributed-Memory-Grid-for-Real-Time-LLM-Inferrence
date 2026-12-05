import os
from functools import lru_cache
class ModelRunner:
    def __init__(self):
        self.backend=os.getenv("MODEL_BACKEND","mock").lower()
        self.model_id=os.getenv("MODEL_ID","sshleifer/tiny-gpt2")
        self.device=os.getenv("DEVICE","cpu")
        self._model=None
        self._tokenizer=None
    def generate(self,prompt:str,max_new_tokens:int,temperature:float)->dict:
        if self.backend!="hf":
            preview=prompt.strip().replace("\n","")
            output=("[MOCK INFERENCE] The worker recieved your request successfully." f"Prompt preview:{preview[:180]}."
                    "This response validates the master-to-worker routing pipeline.")
            return {"output":output,"backned":"mock"}