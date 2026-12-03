import pytest
from pydantic import ValidationError
from master.schemas import GenerateRequest

def test_valid_request():
    request = GenerateRequest(prompt="Hello", max_new_tokens=20, temperature=0.5)
    assert request.prompt == "Hello"
    assert request.max_new_tokens == 20

def test_empty_prompt_is_rejected():
    with pytest.raises(ValidationError):
        GenerateRequest(prompt="   ")