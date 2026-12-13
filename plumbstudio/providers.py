"""Read the shared PlumbCenter provider config and generate channel copy.

The API key is never written to providers.json, logs, exceptions, or return
metadata. Keys are resolved from the OS keyring, a Windows DPAPI blob, or an
environment variable, in that order.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .generator import channel_max_length

# Virtual combo value used by the desktop UI for "whatever PlumbCenter saved".
PLUMBCENTER = "plumbcenter"
APP_ID = "plumbstudio"
KEYRING_SERVICE = "plumbnote"

SUPPORTED_TYPES = (
    "openai",
    "anthropic",
    "gemini",
    "openrouter",
    "groq",
    "zai",
    "ollama",
    "kilo",
)

_TYPE_ALIASES = {
    "google": "gemini",
    "google/gemini": "gemini",
    "google-gemini": "gemini",
    "z.ai": "zai",
    "z-ai": "zai",
    "zhipu": "zai",
    "glm": "zai",
}

# Defaults used when PlumbCenter's providers.json does not set base_url/model.
# Kilo is called as an OpenAI-compatible API ({base}/chat/completions). This
# base and path have not been checked against the live service, and PlumbCenter's
# catalog uses https://api.kilo.ai/api/gateway; a base_url in providers.json wins.
_CATALOG: Dict[str, Dict[str, Any]] = {
    "openai": {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4.1-mini",
        "key_env": "OPENAI_API_KEY",
        "needs_key": True,
    },
    "anthropic": {
        "name": "Anthropic",
        "base_url": "https://api.anthropic.com",
        "default_model": "claude-sonnet-4-20250514",
        "key_env": "ANTHROPIC_API_KEY",
        "needs_key": True,
    },
    "gemini": {
        "name": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.5-flash",
        "key_env": "GEMINI_API_KEY",
        "needs_key": True,
    },
    "openrouter": {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "openai/gpt-4.1-mini",
        "key_env": "OPENROUTER_API_KEY",
        "needs_key": True,
    },
    "groq": {
        "name": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "key_env": "GROQ_API_KEY",
        "needs_key": True,
    },
    "zai": {
        "name": "Z.ai",
        "base_url": "https://api.z.ai/api/paas/v4",
        "default_model": "glm-4.5-air",
        "key_env": "ZAI_API_KEY",
        "needs_key": True,
    },
    "ollama": {
        "name": "Ollama",
        "base_url": "http://127.0.0.1:11434",
        "default_model": "llama3.2",
        "key_env": "",
        "needs_key": False,
    },
    "kilo": {
        "name": "Kilo",
        "base_url": "https://api.kilo.ai/api/openrouter",
        "default_model": "auto",
        "key_env": "KILO_API_KEY",
        "needs_key": True,
    },
}

_ENV_FALLBACKS = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openrouter": ("OPENROUTER_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "zai": ("ZAI_API_KEY", "Z_AI_API_KEY"),
    "kilo": ("KILO_API_KEY",),
    "ollama": ("OLLAMA_API_KEY",),
}

_SECRET_METHODS = {"", "keyring", "dpapi", "env", "none"}
_META_KEYS = {"version", "defaults", "providers"}
_SECRET_MARKERS = (
    "api_key",
    "apikey",
    "token",
    "password",
    "passwd",
    "secret",
    "credential",
    "authorization",
    "bearer",
)
_READ_LIMIT = 1_000_000
_TIMEOUT_SECONDS = 30


@dataclass
class Provider:
    """Configured provider. Repr and to_dict never include key material."""

    id: str
    type: str
    name: str
    enabled: bool
    base_url: str
    default_model: str
    secret: str = "keyring"
    key_env: str = ""
    needs_key: bool = True
    dpapi_blob: Optional[bytes] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "name": self.name,
            "enabled": self.enabled,
            "base_url": self.base_url,
            "default_model": self.default_model,
            "secret": self.secret if self.secret in _SECRET_METHODS else "keyring",
            "key_env": self.key_env,
            "needs_key": self.needs_key,
        }

    def __repr__(self) -> str:
        return (
            f"Provider(id={self.id!r}, type={self.type!r}, enabled={self.enabled!r})"
        )


ProviderConfig = Provider


def default_providers_path() -> Path:
    """Return ~/.plumbnote/providers.json, or $PLUMBNOTE_HOME/providers.json."""
    home = os.environ.get("PLUMBNOTE_HOME")
    if home:
        return Path(home).expanduser() / "providers.json"
    return Path.home() / ".plumbnote" / "providers.json"


def load_providers(path: Optional[str] = None) -> Dict[str, Any]:
    """Load provider metadata. Missing or invalid files return an empty config.

    The returned dict is safe to log: API keys and DPAPI blobs are omitted.
    """
    providers, defaults, version = _load_model(path)
    return {
        "version": version,
        "providers": {pid: provider.to_dict() for pid, provider in providers.items()},
        "defaults": defaults,
    }


def list_providers(path: Optional[str] = None) -> List[str]:
    """Return enabled provider ids from the shared config."""
    providers, _defaults, _version = _load_model(path)
    return [provider.id for provider in providers.values() if provider.enabled]


def get_provider(
    name: Optional[str] = None,
    path: Optional[str] = None,
) -> Optional[Provider]:
    """Return one provider.

    With no name, use the plumbstudio default when it is enabled, otherwise the
    first enabled provider. An explicit name is returned even if it is disabled.
    ``plumbcenter`` selects the shared plumbstudio default.
    """
    providers, defaults, _version = _load_model(path)
    if not providers:
        return None

    if name is None or _is_default_token(name):
        preferred = defaults.get(APP_ID) or defaults.get("plumbstudio")
        if isinstance(preferred, str):
            found = _match_provider(providers, preferred)
            if found is not None and found.enabled:
                return found
        for provider in providers.values():
            if provider.enabled:
                return provider
        return None

    return _match_provider(providers, name)


class AIUnavailable(Exception):
    """Why AI copy could not be produced. The message never contains the API key."""


@dataclass
class AIStatus:
    """Whether AI generation can be tried, checked offline. Never holds the key itself.

    ``reason`` is one short line (also used as the per-channel fallback notice);
    ``fix`` says what to do about it. ``config_error`` marks a providers.json
    that exists but cannot be read or parsed.
    """

    ready: bool
    reason: str
    fix: str
    config_path: Path
    provider: Optional[str] = None
    model: str = ""
    host: str = ""
    key_source: str = ""
    config_error: bool = False


def ai_status(provider_name: Optional[str] = None, path: Optional[str] = None) -> AIStatus:
    """Say whether AI generation is set up, and if not, exactly what is missing.

    Reads providers.json and looks the key up the same way generation does
    (keyring, DPAPI file, environment). Nothing is sent over the network.
    """
    return _preflight(provider_name, path)[0]


def _preflight(
    provider_name: Optional[str], path: Optional[str]
) -> Tuple[AIStatus, Optional[Provider], Optional[str]]:
    config_path = _resolve_path(path)

    def missing(reason: str, fix: str, **extra: Any) -> Tuple[AIStatus, None, None]:
        return AIStatus(False, reason, fix, config_path, **extra), None, None

    center = "Open PlumbCenter, add a provider and save its API key"
    try:
        exists = config_path.is_file()
        if exists:
            json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        detail = (exc.strerror or str(exc)) if isinstance(exc, OSError) else f"not valid JSON: {exc}"
        return missing(
            f"the AI provider file {config_path} cannot be read ({detail})",
            "Fix or delete the file, then save the provider again in PlumbCenter.",
            config_error=True,
        )
    if not exists:
        return missing(
            f"no AI provider is set up ({config_path} does not exist)",
            f"{center}, or set PLUMBNOTE_HOME to the folder that holds providers.json.",
        )

    provider = get_provider(provider_name, path)
    if provider is None:
        if provider_name and not _is_default_token(provider_name):
            return missing(
                f"no AI provider named {provider_name!r} in {config_path}",
                "Check the name in PlumbCenter, or leave the provider out to use the default.",
            )
        return missing(
            f"no enabled AI provider in {config_path}",
            f"{center}, or enable one that is already there.",
        )
    info = {"provider": provider.id, "model": provider.default_model}
    if not provider.enabled:
        return missing(f"AI provider {provider.id} is disabled", "Enable it in PlumbCenter.", **info)
    if not provider.base_url or not _url_is_allowed(provider.base_url):
        return missing(
            f"provider {provider.id} has no usable base URL (https, or http to this machine)",
            "Set its base URL in PlumbCenter.",
            **info,
        )
    if provider.type not in SUPPORTED_TYPES:
        return missing(
            f"provider type {provider.type!r} is not supported",
            f"Pick one of: {', '.join(SUPPORTED_TYPES)}.",
            **info,
        )
    info["host"] = urllib.parse.urlsplit(provider.base_url).hostname or ""

    api_key, source = _find_api_key(provider, config_path)
    if provider.needs_key and not api_key:
        env_names = _env_names(provider)
        env_hint = f", or set {' or '.join(env_names)}" if env_names else ""
        return missing(
            f"no API key found for {provider.id}",
            f"Save the key for {provider.id} in PlumbCenter (OS keyring, service "
            f"{KEYRING_SERVICE!r}, account {provider.id!r}){env_hint}.",
            **info,
        )
    status = AIStatus(
        True,
        f"{provider.id} is ready",
        "",
        config_path,
        key_source=source if api_key else "not needed",
        **info,
    )
    return status, provider, api_key


def generate_channel_copy_ai(
    brief: Any,
    channel: str,
    provider: Optional[str] = None,
    path: Optional[str] = None,
    failures: Optional[Dict[str, str]] = None,
) -> Tuple[str, Optional[str]]:
    """Generate channel copy with the configured provider, or fall back to the local template.

    Missing config, a missing key, HTTP and network failures and unusable replies
    fall back to the template without raising; the reason is stored in
    ``failures[channel]`` when a dict is passed, so the user can be told why.
    """
    try:
        return _try_generate(brief, channel, provider, path)
    except AIUnavailable as exc:
        reason = str(exc)
    except Exception as exc:  # an unexpected payload must not stop generation
        reason = f"unexpected error ({type(exc).__name__})"
    if failures is not None:
        failures[channel] = reason
    return _template_copy(brief, channel)


def _template_copy(brief: Any, channel: str) -> Tuple[str, Optional[str]]:
    from .generator import _generate_channel_copy

    return _generate_channel_copy(brief, channel)


def _try_generate(
    brief: Any,
    channel: str,
    provider_name: Optional[str],
    path: Optional[str],
) -> Tuple[str, Optional[str]]:
    status, provider, api_key = _preflight(provider_name, path)
    if not status.ready or provider is None:
        raise AIUnavailable(status.reason)

    request = _build_request(provider, brief, channel, api_key)
    if request is None:
        raise AIUnavailable(f"provider type {provider.type!r} is not supported")

    try:
        raw = _read_response(request)
    except urllib.error.HTTPError as exc:
        raise AIUnavailable(f"{provider.id} answered HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise AIUnavailable(f"could not reach {provider.id} ({_redact(str(exc.reason), api_key or '')})") from None
    except (OSError, ValueError) as exc:  # timeouts, TLS and socket errors
        raise AIUnavailable(f"could not reach {provider.id} ({type(exc).__name__})") from None

    text = _extract_text(provider.type, raw)
    if not text:
        raise AIUnavailable(f"{provider.id} sent no usable reply (not an API response, or an error)")
    parsed = _parse_copy(text, channel)
    if parsed is None:
        raise AIUnavailable(f"{provider.id} reply had no JSON object with a body")
    body, subject = parsed
    # After parsing, so a key spelled with JSON unicode escapes is caught too.
    return _redact(body, api_key), _redact(subject, api_key)


def _load_model(
    path: Optional[str],
) -> Tuple[Dict[str, Provider], Dict[str, str], int]:
    target = _resolve_path(path)
    try:
        if not target.is_file():
            return {}, {}, 1
        text = target.read_text(encoding="utf-8")
        data = json.loads(text)
    except Exception:
        return {}, {}, 1

    if isinstance(data, dict):
        version = data.get("version", 1)
        try:
            version = int(version)
        except (TypeError, ValueError):
            version = 1
        defaults = _clean_defaults(data.get("defaults"))
        entries = _provider_entries(data)
    elif isinstance(data, list):
        version = 1
        defaults = {}
        entries = _provider_entries(data)
    else:
        return {}, {}, 1

    providers: Dict[str, Provider] = {}
    for key, item in entries:
        provider = _parse_provider(key, item)
        if provider is not None:
            providers[provider.id] = provider
    return providers, defaults, version


def _resolve_path(path: Optional[str]) -> Path:
    if path is None:
        return default_providers_path()
    return Path(path)


def _clean_defaults(raw: Any) -> Dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    cleaned: Dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, str) and value.strip():
            cleaned[key.strip()] = value.strip()
    return cleaned


def _provider_entries(data: Any) -> List[Tuple[str, Dict[str, Any]]]:
    items: List[Tuple[str, Dict[str, Any]]] = []
    if isinstance(data, list):
        source = data
        for index, item in enumerate(source):
            if isinstance(item, dict):
                items.append((str(item.get("id") or item.get("name") or index), item))
        return items

    if not isinstance(data, dict):
        return items

    providers_field = data.get("providers")
    if isinstance(providers_field, list):
        for index, item in enumerate(providers_field):
            if isinstance(item, dict):
                items.append((str(item.get("id") or item.get("name") or index), item))
        return items
    if isinstance(providers_field, dict):
        source = providers_field
    else:
        source = {
            key: value
            for key, value in data.items()
            if key not in _META_KEYS
        }

    for key, item in source.items():
        if isinstance(item, dict) and not _is_secret_key(str(key)):
            items.append((str(key), item))
    return items


def _parse_provider(fallback_id: str, raw: Dict[str, Any]) -> Optional[Provider]:
    provider_id = _as_str(raw.get("id") or fallback_id).strip()
    if not provider_id or _is_secret_key(provider_id):
        return None

    provider_type = _normalize_type(_as_str(raw.get("type") or raw.get("provider")), provider_id)
    catalog = _CATALOG.get(provider_type, {})
    name = _as_str(raw.get("name") or catalog.get("name") or provider_id).strip() or provider_id
    enabled = _as_bool(raw.get("enabled"), default=True)
    base_url = _as_str(raw.get("base_url") or raw.get("url") or catalog.get("base_url") or "").strip()
    default_model = _as_str(
        raw.get("default_model") or raw.get("model") or catalog.get("default_model") or ""
    ).strip()
    key_env = _as_str(raw.get("key_env") or catalog.get("key_env") or "").strip()
    if "needs_key" in raw:
        needs_key = _as_bool(raw.get("needs_key"), default=bool(catalog.get("needs_key", True)))
    else:
        needs_key = bool(catalog.get("needs_key", provider_type != "ollama"))

    secret_method, blob = _secret_method(raw.get("secret"))
    return Provider(
        id=provider_id,
        type=provider_type,
        name=name,
        enabled=enabled,
        base_url=base_url,
        default_model=default_model,
        secret=secret_method,
        key_env=key_env,
        needs_key=needs_key,
        dpapi_blob=blob,
    )


def _secret_method(value: Any) -> Tuple[str, Optional[bytes]]:
    if not isinstance(value, str):
        return "keyring", None
    text = value.strip()
    lowered = text.lower()
    if lowered in _SECRET_METHODS:
        return lowered or "keyring", None
    if lowered.startswith("dpapi:"):
        encoded = text.split(":", 1)[1].strip()
        try:
            blob = base64.b64decode(encoded, validate=True)
        except Exception:
            return "dpapi", None
        return "dpapi", blob or None
    # Anything else is treated as a storage hint, never as the key itself.
    return "keyring", None


def _normalize_type(raw: str, provider_id: str) -> str:
    for candidate in (raw, provider_id):
        value = (candidate or "").strip().lower()
        value = _TYPE_ALIASES.get(value, value)
        if value in SUPPORTED_TYPES:
            return value
    fallback = (raw or provider_id or "").strip().lower()
    return _TYPE_ALIASES.get(fallback, fallback)


def _match_provider(providers: Dict[str, Provider], name: str) -> Optional[Provider]:
    wanted = name.strip().lower()
    if not wanted:
        return None
    for provider in providers.values():
        if provider.id.lower() == wanted or provider.name.lower() == wanted or provider.type.lower() == wanted:
            return provider
    return None


def _is_default_token(name: str) -> bool:
    return name.strip().lower() in {PLUMBCENTER, APP_ID, "default"}


def _find_api_key(provider: Provider, config_path: Path) -> Tuple[Optional[str], str]:
    """The key and where it came from (a label safe to show; never the key)."""
    if provider.secret == "none":
        return None, ""
    if provider.secret == "dpapi" or provider.dpapi_blob:
        key = _dpapi_key(provider, config_path)
        if key:
            return key, "Windows DPAPI"
    if provider.secret != "env":
        key = _keyring_get(KEYRING_SERVICE, provider.id)
        if key:
            return key, "OS keyring"
        # PlumbCenter may record "keyring" but fall back to a DPAPI file when no keyring works.
        key = _dpapi_key(provider, config_path)
        if key:
            return key, "Windows DPAPI"
    for name in _env_names(provider):
        value = os.environ.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip(), f"environment variable {name}"
    return None, ""


def _dpapi_key(provider: Provider, config_path: Path) -> Optional[str]:
    blob = provider.dpapi_blob
    if blob is None:
        blob = _read_dpapi_file(provider.id, config_path)
    if not blob:
        return None
    try:
        value = _unprotect_dpapi(blob)
    except Exception:
        return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _secret_filename(provider_id: str) -> Optional[str]:
    """PlumbCenter's file name for a secret (same rule as its ``_safe_filename``).

    Characters outside ``[A-Za-z0-9._-]`` become ``_``, so an id can never walk out
    of the secrets folder; None when nothing usable is left.
    """
    slug = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in provider_id).strip("._")
    return slug or None


def _read_dpapi_file(provider_id: str, config_path: Path) -> Optional[bytes]:
    name = _secret_filename(provider_id)
    if name is None:
        return None
    roots = [config_path.parent]
    home = os.environ.get("PLUMBNOTE_HOME")
    roots.append(Path(home).expanduser() if home else Path.home() / ".plumbnote")
    # Contract name first (secrets/<id>.bin, what PlumbCenter writes today), then the
    # legacy names, so a leftover .dpapi never serves a key that has since been replaced.
    candidates = [root / "secrets" / f"{name}.bin" for root in roots]
    for root in roots:
        candidates += [root / "secrets" / f"{name}.dpapi", root / f"{name}.dpapi"]
    seen = set()
    for candidate in candidates:
        marker = str(candidate)
        if marker in seen:
            continue
        seen.add(marker)
        try:
            if candidate.is_file():
                return candidate.read_bytes()
        except OSError:
            continue
    return None


def _unprotect_dpapi(blob: bytes) -> Optional[str]:
    """Decrypt a Windows DPAPI blob. Returns None off Windows or on failure."""
    if not blob or sys.platform != "win32":
        return None
    return _crypt_unprotect(blob)


def _crypt_unprotect(blob: bytes) -> Optional[str]:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    buffer = ctypes.create_string_buffer(blob)
    in_blob = DATA_BLOB(len(blob), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        return None
    try:
        raw = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    return raw.decode("utf-8")


def _keyring_get(service: str, username: str) -> Optional[str]:
    try:
        import keyring
    except ImportError:
        return None
    getter = getattr(keyring, "get_password", None)
    if not callable(getter):
        return None
    try:
        value = getter(service, username)
    except Exception:
        return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _env_names(provider: Provider) -> List[str]:
    names: List[str] = []
    if provider.key_env:
        names.append(provider.key_env)
    for name in _ENV_FALLBACKS.get(provider.type, ()):
        if name not in names:
            names.append(name)
    return names


def _build_request(
    provider: Provider,
    brief: Any,
    channel: str,
    api_key: Optional[str],
) -> Optional[urllib.request.Request]:
    prompt = _copy_prompt(brief, channel)
    provider_type = provider.type
    if provider_type == "anthropic":
        url = _anthropic_url(provider.base_url)
        payload = {
            "model": provider.default_model,
            # Room for the channel's longest allowed copy plus JSON; a cut-off reply is invalid JSON.
            "max_tokens": min(8192, channel_max_length(brief, channel) // 2 + 1024),
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if api_key:
            headers["x-api-key"] = api_key
    elif provider_type == "gemini":
        model = urllib.parse.quote(provider.default_model or "gemini-2.5-flash", safe="")
        url = provider.base_url.rstrip("/") + f"/models/{model}:generateContent"
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        headers = {"content-type": "application/json"}
        if api_key:
            headers["x-goog-api-key"] = api_key
    elif provider_type == "ollama" and not provider.base_url.rstrip("/").endswith("/v1"):
        url = provider.base_url.rstrip("/") + "/api/chat"
        payload = {
            "model": provider.default_model or "llama3.2",
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        headers = {"content-type": "application/json"}
        if api_key:
            headers["authorization"] = f"Bearer {api_key}"
    elif provider_type in SUPPORTED_TYPES or provider.base_url:
        root = provider.base_url.rstrip("/")
        if root.endswith("/chat/completions"):
            url = root
        else:
            url = root + "/chat/completions"
        payload = {
            "model": provider.default_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        }
        headers = {"content-type": "application/json"}
        if api_key:
            headers["authorization"] = f"Bearer {api_key}"
    else:
        return None

    if not _url_is_allowed(url):
        return None
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    return request


def _anthropic_url(base_url: str) -> str:
    root = base_url.rstrip("/")
    if root.endswith("/messages"):
        return root
    if root.endswith("/v1"):
        return root + "/messages"
    return root + "/v1/messages"


def _copy_prompt(brief: Any, channel: str) -> str:
    brand = getattr(brief, "brand", None)
    voice = getattr(brand, "voice", "") if brand else ""
    banned = getattr(brand, "banned_terms", []) if brand else []
    facts = getattr(brief, "product_facts", []) or []
    lines = [
        "Write marketing copy as JSON only.",
        'Schema: {"subject": string or null, "body": string}',
        GROUNDING_RULE,
        f"Channel: {channel}",
        f"Product (use this exact name): {getattr(brief, 'product', '')}",
        f"Benefit: {getattr(brief, 'benefit', '')}",
        f"CTA (include this exact text in the body): {getattr(brief, 'cta', '')}",
        f"Audience (include this exact text for Social): {getattr(brief, 'audience', '')}",
    ]
    if facts:
        lines.append("Product facts: " + "; ".join(str(fact) for fact in facts))
    notes = getattr(brief, "audience_notes", "") or ""
    if notes:
        lines.append(f"Audience notes: {notes}")
    guidelines = getattr(brief, "editorial_guidelines", "") or ""
    if guidelines:
        lines.append(f"Editorial guidelines: {guidelines}")
    if voice:
        lines.append(f"Brand voice: {voice}")
    if banned:
        lines.append("Do not use these terms: " + ", ".join(str(term) for term in banned))
    if channel in ("Email", "Blog"):
        lines.append("Include a subject line.")
    else:
        lines.append("Set subject to null.")
    return "\n".join(lines)


# Sent with every request; the same rule is enforced afterwards by the
# unsupported_claims guideline check, because a model can ignore instructions.
GROUNDING_RULE = (
    "Use only the facts given below. Do not invent statistics, numbers, prices, performance "
    "figures, customer quotes, testimonials, awards, certifications, compliance claims or "
    "guarantees. If a detail is not provided, leave it out."
)


def _read_response(request: urllib.request.Request) -> str:
    with _urlopen(request, _TIMEOUT_SECONDS) as response:
        raw = response.read(_READ_LIMIT)
    return raw.decode("utf-8", errors="replace")


def _urlopen(request: urllib.request.Request, timeout: float):
    opener = urllib.request.build_opener(_SameHostRedirectHandler)
    return opener.open(request, timeout=timeout)


class _SameHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects that would send the provider key anywhere else.

    Scheme, host and port must all stay the same (no https->http downgrade,
    no other port on the same host).
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        old = urllib.parse.urlsplit(req.full_url)
        new = urllib.parse.urlsplit(urllib.parse.urljoin(req.full_url, newurl))
        if (old.scheme, (old.hostname or "").lower(), old.port) != (
            new.scheme, (new.hostname or "").lower(), new.port
        ):
            raise urllib.error.URLError("refusing a redirect to another origin")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _extract_text(provider_type: str, raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return ""  # a proxy or captive-portal page is not model output
    if not isinstance(payload, dict):
        return ""
    if payload.get("error"):
        return ""
    if provider_type == "anthropic":
        parts = payload.get("content") or []
        return "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict)
        )
    if provider_type == "gemini":
        candidates = payload.get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            parts = candidates[0].get("content", {}).get("parts") or []
            return "".join(
                part.get("text", "")
                for part in parts
                if isinstance(part, dict)
            )
        return ""
    if provider_type == "ollama" and isinstance(payload.get("message"), dict):
        return str(payload["message"].get("content") or "")
    choices = payload.get("choices") or []
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        if isinstance(message, dict):
            return str(message.get("content") or "")
    return ""


def _parse_copy(text: str, channel: str) -> Optional[Tuple[str, Optional[str]]]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[: cleaned.rfind("```")]
        cleaned = cleaned.strip()

    data = _load_json_object(cleaned)
    if isinstance(data, dict) and isinstance(data.get("body"), str) and data["body"].strip():
        subject = data.get("subject")
        if not isinstance(subject, str) or not subject.strip():
            subject_out = None
        else:
            subject_out = subject.strip()
        if channel in ("Social", "LinkedIn"):
            subject_out = subject_out or None
        return data["body"].strip(), subject_out
    return None


def _load_json_object(text: str) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    if isinstance(data, dict):
        return data
    return None


def _url_is_allowed(url: str) -> bool:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme == "https":
        return True
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "http" and host in {"127.0.0.1", "localhost", "::1"}


def _redact(text: str, secret: Optional[str]) -> str:
    if not text or not secret:
        return text
    return text.replace(secret, "[redacted]")


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in _SECRET_MARKERS)


def _as_str(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    return str(value)


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    return default
