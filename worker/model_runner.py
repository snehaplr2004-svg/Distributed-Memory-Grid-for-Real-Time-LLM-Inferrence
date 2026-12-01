import os
from functools import lru_cache

class ModelRunner:
    def __init__(self):
        self.backend = os.getenv("MODEL_BACKEND", "mock").lower()
        self.model_id = os.getenv("MODEL_ID", "sshleifer/tiny-gpt2")
        self.device = os.getenv("DEVICE", "cpu")
        self._model = None
        self._tokenizer = None

    def _load_model(self):
        if self._model is not None:
            return
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self._tokenizer = AutoTokenizer.from_pretrained(self.model_id)
        self._model = AutoModelForCausalLM.from_pretrained(self.model_id)
        self._model.to(self.device)
        self._model.eval()

    def generate(self, prompt: str, max_new_tokens: int, temperature: float) -> dict:
        if self.backend != "hf":
            preview = prompt.strip().replace("\n", " ")
            output = (
                "[MOCK INFERENCE] The worker received your request successfully. "
                f"Prompt preview: {preview[:180]}. "
                "This response validates the master-to-worker routing pipeline."
            )
            return {"output": output, "backend": "mock"}

        import torch
        self._load_model()
        inputs = self._tokenizer(prompt, return_tensors="pt").to(self.device)
        kwargs = {"max_new_tokens": max_new_tokens, "do_sample": temperature > 0}
        if temperature > 0:
            kwargs["temperature"] = temperature
        with torch.inference_mode():
            generated = self._model.generate(**inputs, **kwargs)
        text = self._tokenizer.decode(generated[0], skip_special_tokens=True)
        return {"output": text, "backend": f"huggingface:{self.model_id}"}

runner = ModelRunner()
