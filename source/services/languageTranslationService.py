import hashlib
import json
import os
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

redis_client = redis.from_url(
    os.getenv("REDIS_URL"),
    password=os.getenv("REDIS_PASSWORD") if os.getenv("REDIS_PASSWORD") else None,
    decode_responses=True
)

class TranslationService:
    def __init__(self, model: str):
        self.model = model

    def get_cache_key(self, text: str, target_lang: str) -> str:
        content_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
        return f"i18n:{target_lang}:{content_hash}"

    async def translate_batch(self, texts: List[str], target_lang: str) -> Dict[str, str]:
        """Translates a small chunk of strings."""
        if not texts:
            return {}

        # Optimized System Prompt: "Strict Mode" for speed
        system_message = (
            f"Translate to {target_lang}. Input is a JSON list. "
            "Return ONLY a JSON object with original keys and translated values. "
            "Maintain technical accuracy. No conversational filler."
        )
        
        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": json.dumps(texts)}
                ],
                response_format={"type": "json_object"},
                temperature=0  # Faster, deterministic output
            )
            
            raw_content = response.choices[0].message.content
            return json.loads(raw_content)
        except Exception as e:
            print(f"Error in translate_batch chunk: {e}")
            return {}

    async def process_data(self, data: List[Dict], fields: List[str], target_lang: str):
        start = time.time()
        if target_lang.lower() in ["en", "english", "en-english"]:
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
        cached_values = await redis_client.mget(*all_ckeys)
        
        cache_map = {}
        needed_translations = []

        for text, cached_val, ckey in zip(all_texts, cached_values, all_ckeys):
            if cached_val:
                cache_map[ckey] = cached_val
            else:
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
            
            # Batch save to Redis using a Pipeline
            async with redis_client.pipeline(transaction=True) as pipe:
                for original, translated in new_translations.items():
                    ckey = self.get_cache_key(original, target_lang)
                    await pipe.setex(ckey, 2592000, translated)
                    cache_map[ckey] = translated
                await pipe.execute()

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