# pip install fastapi uvicorn redis azure-ai-translation-text

import hashlib
import json
import os
from typing import List, Dict, Any
from fastapi import FastAPI, Query
import redis.asyncio as redis
from openai import AsyncAzureOpenAI

app = FastAPI()

# 1. Setup Clients
# Using the env variables you provided
client = AsyncAzureOpenAI(
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")
)

redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://redis.ethan.svc.cluster.local:6378"), decode_responses=True)

class TranslationService:
    def __init__(self, model: str):
        self.model = model

    def get_cache_key(self, text: str, target_lang: str) -> str:
        content_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
        return f"i18n:{target_lang}:{content_hash}"

    async def translate_batch(self, texts: List[str], target_lang: str) -> Dict[str, str]:
        """Translates a list of strings in a single GPT-4 call."""
        if not texts:
            return {}

        prompt = f"Translate the following JSON list of strings into {target_lang}. Return ONLY a JSON list of strings in the same order."
        
        response = await client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You are a professional translator. Output only valid JSON lists."},
                {"role": "user", "content": f"{prompt}\n{json.dumps(texts)}"}
            ],
            response_format={"type": "json_object"} # Ensures GPT-4 returns valid JSON
        )
        
        # Parse the response (GPT-4 might wrap it in an object like {"translations": [...]})
        result = json.loads(response.choices[0].message.content)
        # Extract the list regardless of key name GPT uses
        translated_list = list(result.values())[0] if isinstance(result, dict) else result
        return dict(zip(texts, translated_list))

    async def process_data(self, data: List[Dict], fields: List[str], target_lang: str):
        if target_lang.lower() in ["en", "english"]:
            return data

        # Step A: Collect all strings that need translation (check Redis first)
        needed_translations = []
        cache_map = {} # To keep track of what we already have

        for item in data:
            for field in fields:
                val = item.get(field)
                if not val: continue
                
                texts_to_check = val if isinstance(val, list) else [val]
                for text in texts_to_check:
                    ckey = self.get_cache_key(text, target_lang)
                    cached = await redis_client.get(ckey)
                    if cached:
                        cache_map[ckey] = cached
                    else:
                        needed_translations.append(text)
        print("cache_map length : ", len(cache_map))

        # Step B: Call Azure OpenAI for the "Misses"
        if needed_translations:
            # Remove duplicates to save tokens
            unique_needed = list(set(needed_translations))
            new_translations = await self.translate_batch(unique_needed, target_lang)
            
            # Step C: Save new translations to Redis
            for original, translated in new_translations.items():
                ckey = self.get_cache_key(original, target_lang)
                await redis_client.setex(ckey, 2592000, translated) # 30 day TTL
                cache_map[ckey] = translated

        # Step D: Rebuild the final object
        for item in data:
            for field in fields:
                val = item.get(field)
                if not val: continue
                
                if isinstance(val, list):
                    item[field] = [cache_map.get(self.get_cache_key(t, target_lang), t) for t in val]
                else:
                    item[field] = cache_map.get(self.get_cache_key(val, target_lang), val)
        
        print("final data: ", data)
        
        return data

async def get_agents(payload: List[Dict], lang: str = "Spanish"):
    service = TranslationService(model=os.getenv("AZURE_OPENAI_MODEL", "genwizard-clientdemo-gpt4"))
    fields = ["name", "description", "capabilities", "catalog_data_name"]
    
    translated_results = await service.process_data(payload, fields, lang)
    return translated_results