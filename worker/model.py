def _load_model(self):
    if self._model is not None:
        return
    from transformers import AutoModelForCausalLM, AutoTokenizer
    self._tokenizer = AutoTokenizer.from_pretrained(self.model_id)
    self._model = AutoModelForCausalLM.from_pretrained(self.model_id)
    self._model.to(self.device)
    self._model.eval()
