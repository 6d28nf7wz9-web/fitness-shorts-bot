import time
import unittest
from unittest.mock import Mock, patch

import requests

from ai_providers import (
    DEFAULT_GROQ_MODEL,
    DEFAULT_OPENROUTER_MODEL,
    OpenAICompatibleProvider,
    ProviderError,
    build_external_providers,
)


class MultiProviderTests(unittest.TestCase):
    def test_groq_default_uses_supported_replacement_model(self):
        self.assertEqual(DEFAULT_GROQ_MODEL, "openai/gpt-oss-120b")

    def test_provider_order_and_free_defaults(self):
        providers = build_external_providers({
            "GROQ_API_KEY": "groq-test",
            "OPENROUTER_API_KEY": "router-test",
        })
        self.assertEqual([p.name for p in providers], ["Groq", "OpenRouter"])
        self.assertEqual(providers[0].model, DEFAULT_GROQ_MODEL)
        self.assertEqual(providers[1].model, DEFAULT_OPENROUTER_MODEL)

    def test_missing_keys_skip_external_providers(self):
        self.assertEqual(build_external_providers({}), [])

    def test_openrouter_rejects_paid_model(self):
        with self.assertRaisesRegex(ValueError, "Paid OpenRouter models are blocked"):
            build_external_providers({
                "OPENROUTER_API_KEY": "router-test",
                "OPENROUTER_MODEL": "some-vendor/some-paid-model",
            })

    @patch("ai_providers.requests.post")
    def test_groq_uses_chat_completions_and_returns_text(self, post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "choices": [{"message": {"content": '{"topic":"test"}'}}]
        }
        post.return_value = response
        provider = build_external_providers({"GROQ_API_KEY": "secret"})[0]

        result = provider.generate("write JSON")

        self.assertEqual(result.provider, "Groq")
        self.assertEqual(result.text, '{"topic":"test"}')
        self.assertEqual(post.call_args.kwargs["json"]["model"], DEFAULT_GROQ_MODEL)
        self.assertEqual(post.call_args.kwargs["timeout"], 45)

    @patch("ai_providers.time.sleep")
    @patch("ai_providers.requests.post")
    def test_transient_server_error_retries_once(self, post, sleep):
        failed = Mock(status_code=503, text="busy")
        success = Mock(status_code=200)
        success.json.return_value = {
            "choices": [{"message": {"content": '{"ok":true}'}}]
        }
        post.side_effect = [failed, success]
        provider = build_external_providers({"GROQ_API_KEY": "secret"})[0]

        self.assertEqual(provider.generate("prompt").text, '{"ok":true}')
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(2)

    @patch("ai_providers.time.sleep")
    @patch("ai_providers.requests.post")
    def test_quota_error_is_retried_then_surfaces(self, post, sleep):
        post.return_value = Mock(status_code=429, text="rate limit")
        provider = build_external_providers({"GROQ_API_KEY": "secret"})[0]

        with self.assertRaisesRegex(ProviderError, "HTTP 429"):
            provider.generate("prompt")

        self.assertEqual(post.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [10, 30])

    @patch("ai_providers.requests.post")
    def test_openrouter_sends_free_router_model(self, post):
        response = Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": '{"ok":true}'}}]
        }
        post.return_value = response
        provider = build_external_providers({"OPENROUTER_API_KEY": "secret"})[0]

        provider.generate("prompt")

        self.assertEqual(post.call_args.kwargs["json"]["model"], "openrouter/free")
        self.assertIn("HTTP-Referer", post.call_args.kwargs["headers"])


    @patch("ai_providers.time.sleep")
    @patch("ai_providers.requests.post")
    def test_quota_429_is_waited_out_before_moving_on(self, post, sleep):
        quota = Mock(status_code=429, text="quota")
        ok = Mock(status_code=200)
        ok.json.return_value = {"choices": [{"message": {"content": '{"ok": 1}'}}]}
        post.side_effect = [quota, quota, ok]

        provider = OpenAICompatibleProvider("Groq", "key", "https://example.test", "model")
        response = provider.generate("prompt")

        self.assertEqual(response.text, '{"ok": 1}')
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [10, 30])

    @patch("ai_providers.time.sleep")
    @patch("ai_providers.requests.post")
    def test_quota_exhausted_after_retries_moves_to_the_next_provider(self, post, sleep):
        post.return_value = Mock(status_code=429, text="quota")

        provider = OpenAICompatibleProvider("Groq", "key", "https://example.test", "model")
        with self.assertRaises(ProviderError):
            provider.generate("prompt")

        self.assertEqual(post.call_count, 3)


if __name__ == "__main__":
    unittest.main()


class ProviderBudgetTests(unittest.TestCase):
    def test_a_stalled_provider_is_abandoned_at_its_budget(self):
        provider = OpenAICompatibleProvider(
            "OpenRouter", "key", "https://example.invalid", "openrouter/free", budget=1
        )
        provider._generate_once = lambda prompt: (time.sleep(5) or "late")

        started = time.monotonic()
        with self.assertRaisesRegex(ProviderError, "exceeded its 1s budget"):
            provider.generate("prompt")
        self.assertLess(time.monotonic() - started, 4)

    def test_budget_default_is_bounded_and_configurable(self):
        self.assertEqual(OpenAICompatibleProvider("Groq", "k", "u", "m").budget, 150)
        with patch.dict("os.environ", {"PROVIDER_BUDGET_SECONDS": "90"}):
            import importlib
            import ai_providers
            reloaded = importlib.reload(ai_providers)
            self.assertEqual(reloaded.PROVIDER_BUDGET_SECONDS, 90)
        import importlib
        import ai_providers
        importlib.reload(ai_providers)
