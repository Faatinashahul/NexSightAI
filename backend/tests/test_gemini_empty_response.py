"""Gemini provider surfaces a clear, diagnosable error when the model returns
no text (truncated by max_tokens or safety-blocked), instead of a bare None
that crashes downstream with a cryptic 'NoneType has no attribute' error.

Patches the constructed provider's `_client` directly (rather than faking the
google.genai module), since the real SDK may already be imported/cached
elsewhere in the test session.
"""
import pytest
from app.adapters.llm.gemini_provider import GeminiProvider


class _Candidate:
    def __init__(self, finish_reason):
        self.finish_reason = finish_reason


class _Resp:
    def __init__(self, text, finish_reason=None):
        self.text = text
        self.candidates = [_Candidate(finish_reason)] if finish_reason else []
        self.usage_metadata = None


class _FakeModels:
    def __init__(self, resp):
        self._resp = resp

    def generate_content(self, model, contents, config):
        return self._resp


def _provider_with_fake_client(resp):
    provider = GeminiProvider(model="fake-model", api_key="x")
    provider._client = type("FakeClient", (), {"models": _FakeModels(resp)})()
    return provider


def test_empty_text_raises_clear_diagnosable_error():
    provider = _provider_with_fake_client(_Resp(text=None, finish_reason="MAX_TOKENS"))
    with pytest.raises(ValueError) as exc:
        provider.generate("describe these columns", json_mode=True)
    assert "MAX_TOKENS" in str(exc.value)
    assert "max_tokens" in str(exc.value)


def test_normal_text_still_returns_result():
    provider = _provider_with_fake_client(_Resp(text='{"ok": true}'))
    result = provider.generate("hi")
    assert result.text == '{"ok": true}'
