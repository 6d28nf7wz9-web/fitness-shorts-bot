"""Free-tier AI provider adapters for FitFuel script generation.

Provider order is controlled by the caller: Gemini, Groq, then OpenRouter.
OpenRouter is hard-restricted to its free router or explicit :free model IDs.
"""
from dataclasses import dataclass
import os
import threading
import time

import requests


def _positive_int_env(name, default):
    try:
        value = int(os.getenv(name, "").strip())
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_OPENROUTER_MODEL = "openrouter/free"
REQUEST_TIMEOUT_SECONDS = 45
MAX_TRANSIENT_RETRIES = 1
# Free tiers answer 429 in bursts; waiting a little is cheaper than losing the slot.
QUOTA_RETRY_DELAYS = (10, 30)
# requests' timeout is per socket read, not for the whole call: a provider that
# accepts the request and then trickles bytes can hold one call open far longer.
# On 2026-12-12 OpenRouter sat on a single request for 900s with a 45s timeout
# set, and the 11:54 staging run spent its last 30 minutes waiting on it while
# Gemini and Groq never got another turn. Bound each provider by wall clock so
# one slow provider cannot eat the step: 150s still allows one 45s call plus a
# retry and a 429 wait, and three attempts of two providers stay inside the
# 45 minute Write script step.
PROVIDER_BUDGET_SECONDS = _positive_int_env("PROVIDER_BUDGET_SECONDS", 150)


@dataclass
class ProviderResponse:
    text: str
    provider: str
    model: str


class ProviderError(RuntimeError):
    pass


class OpenAICompatibleProvider:
    def __init__(self, name, api_key, endpoint, model, timeout=REQUEST_TIMEOUT_SECONDS,
                 budget=PROVIDER_BUDGET_SECONDS):
        self.name = name
        self.api_key = api_key
        self.endpoint = endpoint
        self.model = model
        self.timeout = timeout
        self.budget = budget

    def generate(self, prompt):
        """Run one provider call under a wall-clock budget.

        The call runs in a daemon thread so a provider that stalls past its
        budget is abandoned instead of blocking the failover chain.
        """
        result = {}
        failure = {}

        def run():
            try:
                result["value"] = self._generate_once(prompt)
            except BaseException as exc:  # re-raised on the calling thread
                failure["exc"] = exc

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(self.budget)
        if worker.is_alive():
            raise ProviderError(
                f"{self.name} exceeded its {self.budget}s budget"
            )
        if "exc" in failure:
            raise failure["exc"]
        return result["value"]

    def _generate_once(self, prompt):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.name == "OpenRouter":
            headers["HTTP-Referer"] = "https://youtube.com/@fitfuel-0"
            headers["X-Title"] = "FitFuel Script Generator"

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You write evidence-aware fitness education scripts. "
                        "Follow the user's prompt exactly and return valid JSON only. "
                        "Do not include markdown fences or commentary."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
        }

        quota_attempt = 0
        transient_attempt = 0
        while True:
            try:
                response = requests.post(
                    self.endpoint,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )
            except (requests.Timeout, requests.ConnectionError) as exc:
                if transient_attempt >= MAX_TRANSIENT_RETRIES:
                    raise ProviderError(f"{self.name} network failure: {exc}") from exc
                transient_attempt += 1
                time.sleep(2)
                continue

            if response.status_code in (500, 502, 503, 504) and transient_attempt < MAX_TRANSIENT_RETRIES:
                transient_attempt += 1
                time.sleep(2)
                continue

            if response.status_code == 429 and quota_attempt < len(QUOTA_RETRY_DELAYS):
                delay = QUOTA_RETRY_DELAYS[quota_attempt]
                quota_attempt += 1
                print(
                    f"{self.name} quota exhausted (429); retry {quota_attempt}/"
                    f"{len(QUOTA_RETRY_DELAYS)} in {delay}s",
                    flush=True,
                )
                time.sleep(delay)
                continue

            if response.status_code >= 400:
                # 401/403 are not worth waiting for: move to the next provider.
                detail = (response.text or "")[:350]
                raise ProviderError(
                    f"{self.name} HTTP {response.status_code}: {detail}"
                )

            try:
                body = response.json()
                text = body["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise ProviderError(
                    f"{self.name} returned an unexpected chat-completion response"
                ) from exc

            if isinstance(text, list):
                text = "".join(
                    part.get("text", "") for part in text if isinstance(part, dict)
                )
            if not isinstance(text, str) or not text.strip():
                raise ProviderError(f"{self.name} returned empty content")

            return ProviderResponse(text=text.strip(), provider=self.name, model=self.model)


def build_external_providers(env=None):
    """Return configured external providers in strict Groq -> OpenRouter order."""
    env = os.environ if env is None else env
    providers = []

    groq_key = env.get("GROQ_API_KEY", "").strip()
    if groq_key:
        model = env.get("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip()
        providers.append(
            OpenAICompatibleProvider(
                "Groq",
                groq_key,
                "https://api.groq.com/openai/v1/chat/completions",
                model,
            )
        )

    openrouter_key = env.get("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        model = env.get("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL).strip()
        if model != "openrouter/free" and not model.endswith(":free"):
            raise ValueError(
                "OPENROUTER_MODEL must be 'openrouter/free' or an explicit ':free' model. "
                "Paid OpenRouter models are blocked to preserve the $0 budget."
            )
        providers.append(
            OpenAICompatibleProvider(
                "OpenRouter",
                openrouter_key,
                "https://openrouter.ai/api/v1/chat/completions",
                model,
            )
        )

    return providers
