import hashlib
import json
import os
import re
import time
import asyncio
from typing import List, Dict, Any
import redis.asyncio as redis
from openai import AsyncAzureOpenAI

# 1. Setup Clients (Global for connection pooling)
client = AsyncAzureOpenAI(
    azure_endpoint=os.getenv("LANG_AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("LANG_AZURE_OPENAI_API_KEY"),
    api_version=os.getenv("LANG_AZURE_OPENAI_API_VERSION")
)

_redis_url = os.getenv("REDIS_URL")
redis_client = (
    redis.from_url(
        _redis_url,
        password=os.getenv("REDIS_PASSWORD") or None,
        decode_responses=True,
    )
    if _redis_url
    else None
)

class TranslationService:
    def __init__(self, model: str):
        self.model = model

    def get_cache_key(self, text: str, target_lang: str) -> str:
        content_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
        return f"i18n:{target_lang}:{content_hash}"

    @staticmethod
    def _normalize_lang(target_lang: str) -> str:
        return (target_lang or "").strip().lower()

    @staticmethod
    def _is_english_lang(lang_norm: str) -> bool:
        return lang_norm in {"en", "english", "en-english"}

    @staticmethod
    def _extract_json_object(raw_content: str) -> Dict[str, Any]:
        if not raw_content:
            return {}

        text = raw_content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\\s*", "", text, flags=re.IGNORECASE).strip()
            text = re.sub(r"\\s*```$", "", text).strip()

        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]

        try:
            parsed = json.loads(text)
        except Exception:
            return {}

        return parsed if isinstance(parsed, dict) else {}

    @staticmethod
    def _to_translation_map(parsed: Dict[str, Any], src_texts: List[str]) -> Dict[str, str]:
        if not parsed:
            return {}

        translations = parsed.get("translations")
        if isinstance(translations, list):
            out: Dict[str, str] = {}
            for src, tgt in zip(src_texts, translations):
                if isinstance(tgt, str) and tgt:
                    out[src] = tgt
            return out

        out: Dict[str, str] = {}
        for src in src_texts:
            tgt = parsed.get(src)
            if isinstance(tgt, str) and tgt:
                out[src] = tgt
        return out

    async def translate_batch(self, texts: List[str], target_lang: str) -> Dict[str, str]:
        """Translates a small chunk of strings."""
        if not texts:
            return {}

        if not self.model:
            print("Translation skipped: LANG_AZURE_OPENAI_DEPLOYMENT is not set.")
            return {}

        system_message = (
            "You are a translation engine. "
            f"Translate every string to {target_lang}. "
            "Input is a JSON array of strings. "
            "Return ONLY a JSON object with a single key 'translations' whose value is a JSON array "
            "of translated strings in the same order and same length as the input. No extra keys."
        )

        messages = [
            {"role": "system", "content": system_message},
            {"role": "user", "content": json.dumps(texts, ensure_ascii=False)},
        ]

        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0,
            )
            raw_content = response.choices[0].message.content or ""
            parsed = self._extract_json_object(raw_content)
            return self._to_translation_map(parsed, texts)
        except Exception as json_mode_error:
            try:
                response = await client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                )
                raw_content = response.choices[0].message.content or ""
                parsed = self._extract_json_object(raw_content)
                return self._to_translation_map(parsed, texts)
            except Exception as fallback_error:
                print(f"Error in translate_batch chunk: {fallback_error}")
                print(f"Initial translate_batch error (json_mode): {json_mode_error}")
                return {}

    async def process_data(self, data: List[Dict], fields: List[str], target_lang: str):
        start = time.time()
        lang_norm = self._normalize_lang(target_lang)
        if self._is_english_lang(lang_norm):
            return data
        if not data:
            return data

        # 1. Collect all unique strings
        text_to_ckey = {}
        for item in data:
            for field in fields:
                val = item.get(field)
                if not val: continue
                texts = val if isinstance(val, list) else [val]
                for t in texts:
                    if t not in text_to_ckey:
                        text_to_ckey[t] = self.get_cache_key(t, target_lang)

        if not text_to_ckey:
            return data

        # 2. Batch Fetch from Redis (MGET)
        all_ckeys = list(text_to_ckey.values())
        all_texts = list(text_to_ckey.keys())
        
        cache_map = {}
        needed_translations = []

        cached_values = None
        if redis_client:
            try:
                cached_values = await redis_client.mget(*all_ckeys)
            except Exception as e:
                print(f"Redis check (MGET) failed (ignored): {e}")
                cached_values = None

        if cached_values is None:
            cached_values = [None] * len(all_ckeys)

        for text, cached_val, ckey in zip(all_texts, cached_values, all_ckeys):
            if isinstance(cached_val, str):
                cached_clean = cached_val.strip()
                if cached_clean and cached_clean != str(text).strip():
                    cache_map[ckey] = cached_val
                    continue

            needed_translations.append(text)

        print(f"Redis check (MGET) took: {time.time() - start:.4f}s")
        mid = time.time()

        # 3. Call Azure with Parallel Chunking
        if needed_translations:
            # Chunking strategy: 20 strings per worker (prevents timeouts/bloat)
            chunk_size = 20 
            chunks = [needed_translations[i:i + chunk_size] for i in range(0, len(needed_translations), chunk_size)]
            
            print(f"Firing {len(chunks)} parallel Azure requests...")
            
            # Fire all chunks simultaneously
            tasks = [self.translate_batch(chunk, target_lang) for chunk in chunks]
            chunk_results = await asyncio.gather(*tasks)
            
            new_translations = {}
            for res in chunk_results:
                new_translations.update(res)
            
            to_cache = {}
            for original in needed_translations:
                translated = new_translations.get(original)
                if not isinstance(translated, str) or not translated:
                    continue
                ckey = self.get_cache_key(original, target_lang)
                cache_map[ckey] = translated
                to_cache[ckey] = translated

            if redis_client and to_cache:
                try:
                    async with redis_client.pipeline(transaction=True) as pipe:
                        for ckey, translated in to_cache.items():
                            await pipe.setex(ckey, 2592000, translated)
                        await pipe.execute()
                except Exception as e:
                    print(f"Redis cache save failed (ignored): {e}")

        print(f"Total Azure (Parallel) took: {time.time() - mid:.4f}s")
        final = time.time()

        # 4. Rebuild the final object
        for item in data:
            for field in fields:
                val = item.get(field)
                if not val: continue
                if isinstance(val, list):
                    item[field] = [cache_map.get(self.get_cache_key(t, target_lang), t) for t in val]
                else:
                    item[field] = cache_map.get(self.get_cache_key(val, target_lang), val)

        print(f"Final response build took: {time.time() - final:.4f}s")
        return data

# 4. Initialize Service Globally
service = TranslationService(model=os.getenv("LANG_AZURE_OPENAI_DEPLOYMENT"))

async def get_agents(payload: List[Dict], lang: str, fields: List[str]):
    return await service.process_data(payload, fields, lang)