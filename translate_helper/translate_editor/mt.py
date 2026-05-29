from __future__ import annotations

import json
import urllib.parse
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import List, Optional, Protocol, Sequence, Tuple

from lxml import etree as ET

from ..core.i18n import LocalizedError
from ..core.xml import find_language, iter_entries_with_id, load_tree, write_tree

GAS_DEFAULT_URL = (
    "https://script.google.com/macros/s/"
    "AKfycbyriRN5Bl5zlylSk20e8kNeQeVt6Ra28rWSQqSFqoMp99K9HYyaecnp9Wb53DludOrp/exec"
)


@dataclass
class MTProviderConfig:
    provider: str  # openai | deepl | gas | mock
    api_key: str = ""
    model: str = "gpt-4o-mini"
    base_url: str = ""


class MTProvider(Protocol):
    def translate_batch(
        self, texts: Sequence[str], source_lang: str, target_lang: str
    ) -> List[str]:
        ...


class MockProvider:
    def translate_batch(
        self, texts: Sequence[str], source_lang: str, target_lang: str
    ) -> List[str]:
        return [f"[{source_lang}->{target_lang}] {t}" for t in texts]


class OpenAIProvider:
    def __init__(self, api_key: str, model: str, base_url: str = ""):
        if not api_key:
            raise LocalizedError(
                "openai_api_key_missing",
                default="OpenAI API key が未指定です",
            )
        self._api_key = api_key
        self._model = model or "gpt-4o-mini"
        self._base = (base_url or "https://api.openai.com").rstrip("/")

    def translate_batch(
        self, texts: Sequence[str], source_lang: str, target_lang: str
    ) -> List[str]:
        out: List[str] = []
        for t in texts:
            prompt = (
                "You are a translation engine. Return only translated text.\n"
                f"Source language: {source_lang}\n"
                f"Target language: {target_lang}\n"
                "Text:\n"
                f"{t}"
            )
            payload = {
                "model": self._model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            }
            req = urllib.request.Request(
                url=f"{self._base}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", errors="replace")
                raise LocalizedError(
                    "openai_api_error",
                    default="OpenAI API error: {code} {message}",
                    code=e.code,
                    message=msg,
                ) from e
            except urllib.error.URLError as e:
                raise LocalizedError(
                    "openai_api_unreachable",
                    default="OpenAI API unreachable: {message}",
                    message=e,
                ) from e
            try:
                text = body["choices"][0]["message"]["content"]
            except Exception as e:
                raise LocalizedError(
                    "openai_response_parse_error",
                    default="OpenAI response parse error: {body}",
                    body=body,
                ) from e
            out.append(str(text).strip())
        return out


class DeepLProvider:
    def __init__(self, api_key: str, base_url: str = ""):
        if not api_key:
            raise LocalizedError(
                "deepl_api_key_missing",
                default="DeepL API key が未指定です",
            )
        self._api_key = api_key
        self._base = (base_url or "https://api-free.deepl.com").rstrip("/")

    def translate_batch(
        self, texts: Sequence[str], source_lang: str, target_lang: str
    ) -> List[str]:
        if not texts:
            return []
        payload = {
            "text": list(texts),
            "target_lang": target_lang.upper(),
            "source_lang": source_lang.upper(),
        }
        req = urllib.request.Request(
            url=f"{self._base}/v2/translate",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"DeepL-Auth-Key {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", errors="replace")
            raise LocalizedError(
                "deepl_api_error",
                default="DeepL API error: {code} {message}",
                code=e.code,
                message=msg,
            ) from e
        except urllib.error.URLError as e:
            raise LocalizedError(
                "deepl_api_unreachable",
                default="DeepL API unreachable: {message}",
                message=e,
            ) from e

        try:
            return [str(item["text"]) for item in body["translations"]]
        except Exception as e:
            raise LocalizedError(
                "deepl_response_parse_error",
                default="DeepL response parse error: {body}",
                body=body,
            ) from e


class GoogleAppsScriptProvider:
    def __init__(self, base_url: str = "", token: str = ""):
        self._base = (base_url or GAS_DEFAULT_URL).strip()
        self._token = (token or "").strip()
        if not self._base:
            raise LocalizedError(
                "gas_url_missing",
                default="Google Apps Script URL が未指定です",
            )

    def translate_batch(
        self, texts: Sequence[str], source_lang: str, target_lang: str
    ) -> List[str]:
        if not str(source_lang or "").strip() or not str(target_lang or "").strip():
            raise LocalizedError(
                "gas_source_target_lang_empty",
                default="GAS source/target language is empty",
            )
        out: List[str] = []
        for t in texts:
            params = urllib.parse.urlencode(
                {
                    "text": t,
                    "source": source_lang,
                    "target": target_lang,
                    **({"token": self._token} if self._token else {}),
                }
            )
            sep = "&" if "?" in self._base else "?"
            req = urllib.request.Request(
                url=f"{self._base}{sep}{params}",
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    body_raw = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", errors="replace")
                raise LocalizedError(
                    "gas_api_error",
                    default="GAS API error: {code} {message}",
                    code=e.code,
                    message=msg,
                ) from e
            except urllib.error.URLError as e:
                raise LocalizedError(
                    "gas_api_unreachable",
                    default="GAS API unreachable: {message}",
                    message=e,
                ) from e

            out.append(_parse_gas_translation(body_raw))
        return out


def apply_machine_translation_to_target(
    source_file: str,
    source_lang: str,
    target_file: str,
    target_lang: str,
    provider_config: MTProviderConfig,
    out_file: Optional[str] = None,
    overwrite_non_empty: bool = False,
    limit: Optional[int] = None,
    progress_cb=None,
    error_cb=None,
) -> Tuple[int, int, str]:
    provider = _build_provider(provider_config)

    src_tree = load_tree(source_file)
    src_lang_el = find_language(src_tree.getroot(), source_lang)
    src_map: dict[str, list[str]] = {}
    for entry in iter_entries_with_id(src_lang_el):
        sid = entry.get("id")
        if sid:
            src_map.setdefault(sid, []).append(entry.text or "")

    tgt_tree = load_tree(target_file)
    tgt_lang_el = find_language(tgt_tree.getroot(), target_lang)
    tgt_entries = list(iter_entries_with_id(tgt_lang_el))

    planned: List[Tuple[ET._Element, str]] = []
    seen_idx: dict[str, int] = {}
    for entry in tgt_entries:
        sid = entry.get("id")
        if not sid:
            continue
        idx = seen_idx.get(sid, 0)
        seen_idx[sid] = idx + 1

        src_list = src_map.get(sid)
        if not src_list:
            continue
        if idx >= len(src_list):
            continue

        current = entry.text or ""
        if current.strip() and not overwrite_non_empty:
            continue
        source_text = src_list[idx]
        if not str(source_text or "").strip():
            # Empty source text should not be sent to MT providers.
            continue
        planned.append((entry, source_text))
        if limit and len(planned) >= limit:
            break

    total = len(planned)
    if total == 0:
        dest = out_file if out_file else target_file
        write_tree(tgt_tree, dest)
        return 0, 0, str(dest)

    translated_count = 0
    failed_count = 0
    for i, (entry, source_text) in enumerate(planned, start=1):
        if progress_cb and (i == 1 or i % 20 == 0 or i == total):
            progress_cb(i, total, f"mt: translating... ({i}/{total})")
        try:
            translated = provider.translate_batch(
                [source_text], source_lang=source_lang, target_lang=target_lang
            )[0]
        except Exception as e:
            failed_count += 1
            if error_cb:
                try:
                    error_cb(i, total, source_text, e)
                except Exception:
                    pass
            continue
        entry.text = ET.CDATA(translated)
        translated_count += 1

    dest = out_file if out_file else target_file
    write_tree(tgt_tree, dest)
    return translated_count, failed_count, str(dest)


def _build_provider(cfg: MTProviderConfig) -> MTProvider:
    name = cfg.provider.strip().lower()
    if name == "openai":
        return OpenAIProvider(api_key=cfg.api_key.strip(), model=cfg.model, base_url=cfg.base_url)
    if name == "deepl":
        return DeepLProvider(api_key=cfg.api_key.strip(), base_url=cfg.base_url)
    if name == "gas":
        return GoogleAppsScriptProvider(base_url=cfg.base_url, token=cfg.api_key.strip())
    if name == "mock":
        return MockProvider()
    raise LocalizedError(
        "mt_provider_invalid",
        default="provider は openai / deepl / gas / mock のいずれかを指定してください",
    )


def _parse_gas_translation(body_raw: str) -> str:
    text = (body_raw or "").strip()
    if not text:
        return ""

    if _looks_like_html_document(text):
        raise LocalizedError(
            "gas_response_html_document",
            default="GAS response looks like HTML (possibly login/permission page). Check GAS deployment URL and sharing settings. preview={preview}",
            preview=_preview_text(text),
        )

    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        return _validate_gas_translation_text(text)

    if isinstance(body, str):
        return _validate_gas_translation_text(body)

    if isinstance(body, dict):
        ok_val = body.get("ok")
        if ok_val is False:
            err = str(body.get("error", "unknown GAS error")).strip()
            raise LocalizedError(
                "gas_api_error_payload",
                default="GAS API error payload: {error}",
                error=err,
            )
        for key in ("translation", "translatedText", "text", "result"):
            val = body.get(key)
            if isinstance(val, str):
                return _validate_gas_translation_text(val)

        data = body.get("data")
        if isinstance(data, dict):
            for key in ("translation", "translatedText", "text", "result"):
                val = data.get(key)
                if isinstance(val, str):
                    return _validate_gas_translation_text(val)

    if isinstance(body, list) and body and isinstance(body[0], str):
        return _validate_gas_translation_text(body[0])

    raise LocalizedError(
        "gas_response_parse_error",
        default="GAS response parse error: {body}",
        body=text,
    )


def _looks_like_html_document(text: str) -> bool:
    t = (text or "").lstrip().lower()
    if t.startswith("<!doctype html") or t.startswith("<html"):
        return True
    return ("<html" in t and "<head" in t and "<body" in t) or "accounts.google.com" in t


def _validate_gas_translation_text(text: str) -> str:
    t = str(text or "").strip()
    if not t:
        return ""
    if _looks_like_html_document(t):
        raise LocalizedError(
            "gas_translation_html_rejected",
            default="GAS translation result is HTML, so it was rejected to prevent broken XML output. preview={preview}",
            preview=_preview_text(t),
        )
    return t


def _preview_text(text: str, max_len: int = 220) -> str:
    t = (text or "").replace("\r", " ").replace("\n", " ").strip()
    if len(t) <= max_len:
        return t
    return t[:max_len] + "..."


def test_mt_provider_translation(
    provider_config: MTProviderConfig,
    text: str = "Hello",
    source_lang: str = "en",
    target_lang: str = "ja",
) -> str:
    provider = _build_provider(provider_config)
    result = provider.translate_batch([text], source_lang=source_lang, target_lang=target_lang)
    if not result:
        raise LocalizedError(
            "mt_test_failed_empty_response",
            default="MT test failed: empty response",
        )
    return str(result[0])
