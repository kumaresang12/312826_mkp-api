import hashlib
import json
import os
import re
import asyncio
from typing import List, Dict, Any
from litellm import acompletion
import redis.asyncio as redis
from connector.database.postgresConnector import get_db_pool
from services.appConfigServicegraphql import get_config_by_type_and_name

async def fetch_llm_config():
    """Fetch LLM configuration from application config store. Returns None if config not found or DB error occurs."""
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, Exception):
            print(f"Database pool error: {str(db_pool)}")
            return None

        llm_config = await get_config_by_type_and_name(db_pool, "LLM", "LITELLM")
        print(f"Fetched LLM config: {llm_config}")

        if not llm_config:
            print("LiteLLM configuration not found in the configuration store.")
            return None

        return llm_config

    except Exception as exc:
        # Log the error but don't fail - execution continues without LLM analysis
        print(f"Failed to fetch LLM config: {str(exc)}")
        return None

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
            llm_config = await fetch_llm_config()
            if not llm_config:
                return {}

            config_data = llm_config.get("config_data") or {}
            secret_data = llm_config.get("secret_data") or {}

            api_key = secret_data.get("token")
            endpoint = config_data.get("endpoint")
            model = config_data.get("model")

            if not model:
                print("Translation skipped: LiteLLM model is not configured.")
                return {}

            response = await acompletion(
                model=model,
                api_base=endpoint,
                api_key=api_key,
                temperature=0,
                messages=messages,
                response_format={"type": "json_object"},
            )
            raw_content = response.choices[0].message.content or ""
            parsed = self._extract_json_object(raw_content)
            return self._to_translation_map(parsed, texts)
        except Exception as json_mode_error:
            try:
                llm_config = await fetch_llm_config()
                if not llm_config:
                    return {}

                config_data = llm_config.get("config_data") or {}
                secret_data = llm_config.get("secret_data") or {}

                response = await acompletion(
                    model=config_data.get("model"),
                    api_base=config_data.get("endpoint"),
                    api_key=secret_data.get("token"),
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
        print("Translation required content lenghth: ", len(needed_translations))


    # 3. Call translation model with parallel chunking
        if needed_translations:
            # Chunking strategy: 20 strings per worker (prevents timeouts/bloat)
            chunk_size = 20 
            chunks = [needed_translations[i:i + chunk_size] for i in range(0, len(needed_translations), chunk_size)]
            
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


        # 4. Rebuild the final object
        for item in data:
            for field in fields:
                val = item.get(field)
                if not val: continue
                if isinstance(val, list):
                    item[field] = [cache_map.get(self.get_cache_key(t, target_lang), t) for t in val]
                else:
                    item[field] = cache_map.get(self.get_cache_key(val, target_lang), val)

        return data

# 4. Initialize Service Globally
service = TranslationService()

async def get_agents(payload: List[Dict], lang: str, fields: List[str]):
    return await service.process_data(payload, fields, lang)