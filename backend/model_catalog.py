"""Read provider catalogs without generating content or forwarding credentials on redirects."""

import json
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .ai_generation import NoRedirect, provider_base
from .provider_adapters import ProviderAdapterError


def list_models(provider, endpoint, credential, opener=None):
    try:
        base = provider_base(provider, endpoint)
    except ValueError:
        raise ProviderAdapterError("Use the default URL or an approved provider endpoint.") from None
    if not credential and provider not in {"ollama", "openrouter"}:
        raise ProviderAdapterError("Choose a saved credential or enter an API key.")
    headers = {"Accept": "application/json"}
    path, collection, field = base + "/models", "data", "id"
    params = {}
    if provider == "gemini":
        headers["x-goog-api-key"] = credential
        collection, field = "models", "name"
        params["pageSize"] = 1000
    elif provider == "anthropic":
        headers.update({"x-api-key": credential, "anthropic-version": "2023-06-01"})
        params["limit"] = 100
    elif provider == "ollama":
        path, collection, field = base.removesuffix("/v1") + "/api/tags", "models", "name"
    if credential and provider not in {"gemini", "anthropic"}:
        headers["Authorization"] = "Bearer " + credential

    fetch = opener or build_opener(NoRedirect()).open
    names, seen = set(), set()
    deadline = monotonic() + 15
    try:
        for _ in range(20):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError
            url = path + ("?" + urlencode(params) if params else "")
            with fetch(Request(url, headers=headers), timeout=min(10, remaining)) as response:
                payload = json.loads(response.read(8 * 1024 * 1024))
            rows = payload[collection]
            if not isinstance(rows, list):
                raise ValueError
            for item in rows:
                name = item.get(field)
                if not isinstance(name, str):
                    continue
                if provider == "gemini":
                    if "generateContent" not in item.get("supportedGenerationMethods", []):
                        continue
                    name = name.removeprefix("models/")
                if 0 < len(name) <= 200 and name.isprintable():
                    names.add(name)
            if provider == "gemini" and payload.get("nextPageToken"):
                key, cursor = "pageToken", payload["nextPageToken"]
            elif provider == "anthropic" and payload.get("has_more"):
                key, cursor = "after_id", payload["last_id"]
            else:
                return sorted(names, key=str.casefold)
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                raise ValueError
            seen.add(cursor)
            params[key] = cursor
    except HTTPError as error:
        message = {
            401: "The provider rejected the API key.",
            403: "This credential cannot list models.",
            429: "Provider rate limit reached. Try again later.",
        }.get(error.code, "The provider could not list models. Check the endpoint.")
        raise ProviderAdapterError(message) from None
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        raise ProviderAdapterError("Could not read the model list. Check the connection or enter a model ID.") from None
    raise ProviderAdapterError("The model list is too large. Enter a model ID.")
