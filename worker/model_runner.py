import os
import httpx


class ModelRunner:
    def __init__(self):
        self.backend = os.getenv("MODEL_BACKEND", "mock").lower()
        self.model_id = os.getenv("MODEL_ID", "sshleifer/tiny-gpt2")
        self.device = os.getenv("DEVICE", "cpu")

        self.ollama_base_url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://127.0.0.1:11434"
        ).rstrip("/")

        self.ollama_model = os.getenv(
            "OLLAMA_MODEL",
            "llama3.2:1b"
        )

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

    def _generate_ollama(
        self,
        prompt: str,
        max_new_tokens: int,
        temperature: float
    ) -> dict:

        payload = {
            "model": self.ollama_model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": max_new_tokens,
                "temperature": temperature
            }
        }

        try:
            response = httpx.post(
                f"{self.ollama_base_url}/api/generate",
                json=payload,
                timeout=180.0
            )

            response.raise_for_status()
            data = response.json()

            output = data.get("response", "").strip()

            if not output:
                raise RuntimeError(
                    "Ollama returned an empty response."
                )

            return {
                "output": output,
                "backend": f"ollama:{self.ollama_model}"
            }

        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Could not communicate with Ollama: {exc}"
            ) from exc

    def generate(
        self,
        prompt: str,
        max_new_tokens: int,
        temperature: float
    ) -> dict:

        if self.backend == "ollama":
            return self._generate_ollama(
                prompt,
                max_new_tokens,
                temperature
            )

        if self.backend == "hf":
            import torch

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

            text = self._tokenizer.decode(
                generated[0],
                skip_special_tokens=True
            )

            return {
                "output": text,
                "backend": f"huggingface:{self.model_id}"
            }

        if self.backend == "mock":
            preview = prompt.strip().replace("\n", " ")

            output = (
                "[MOCK INFERENCE] The worker received your request "
                "successfully. "
                f"Prompt preview: {preview[:180]}. "
                "This response validates the master-to-worker "
                "routing pipeline."
            )

            return {
                "output": output,
                "backend": "mock"
            }

        raise ValueError(
            f"Unsupported MODEL_BACKEND: {self.backend}"
        )


runner = ModelRunner()
