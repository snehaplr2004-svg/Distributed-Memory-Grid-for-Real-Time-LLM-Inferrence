
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from worker.inference_config import (
    MODEL_ID,
    MAX_NEW_TOKENS,
    TEMPERATURE,
    DEVICE
)


class ModelRunner:

    def __init__(self):

        self.model_id = MODEL_ID

        self.device = (
            "cuda" if torch.cuda.is_available() else "cpu"
        ) if DEVICE == "auto" else DEVICE

        self._model = None
        self._tokenizer = None

    def _load_model(self):

        if self._model is not None:
            return

        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_id
        )

        self._model = AutoModelForCausalLM.from_pretrained(
            self.model_id,
            low_cpu_mem_usage=True
        )

        self._model.to(self.device)
        self._model.eval()

    def generate(
        self,
        prompt,
        max_new_tokens=MAX_NEW_TOKENS,
        temperature=TEMPERATURE
    ):

        self._load_model()

        inputs = self._tokenizer(
            prompt,
            return_tensors="pt"
        ).to(self.device)

        kwargs = {
            "max_new_tokens": max_new_tokens,
            "do_sample": temperature > 0
        }

        if temperature > 0:
            kwargs["temperature"] = temperature

        with torch.inference_mode():

            generated = self._model.generate(
                **inputs,
                **kwargs
            )

        output_text = self._tokenizer.decode(
            generated[0],
            skip_special_tokens=True
        )

        return {
            "output": output_text,
            "backend": f"huggingface:{self.model_id}"
        }


runner = ModelRunner()
