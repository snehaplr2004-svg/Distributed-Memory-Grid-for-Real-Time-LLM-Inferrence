def _load_model(self):
    if self._model is not None:
        return
    from transformers import AutoModelForCausalLM, AutoTokenizer
    self._tokenizer = AutoTokenizer.from_pretrained(self.model_id)
    self._model = AutoModelForCausalLM.from_pretrained(self.model_id)
    self._model.to(self.device)
    self._model.eval()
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
