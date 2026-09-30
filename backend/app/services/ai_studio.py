"""
PriceHound Gen 6 — Google AI Studio (Gemini) Intelligence Service.
Autonomous deal reasoning, fake markdown analysis, and natural-language shopping parsing.
Zero new dependencies: uses httpx.AsyncClient to query the Gemini API directly.
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional
import httpx

from app.core.config import settings

logger = logging.getLogger("pricehound.ai_studio")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GoogleAIStudioService:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY", "")
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.fallback_models = ["gemini-3.1-flash-lite", "gemini-3-flash-preview"]

    def is_configured(self) -> bool:
        return bool(self.api_key and len(self.api_key.strip()) > 5)

    async def _generate_content(self, prompt: str, temperature: float = 0.2, timeout: float = 12.0) -> tuple[Optional[str], str]:
        """
        Executes generation against Gemini with multi-model failover across available models.
        Returns (raw_json_text, winning_model).
        """
        if not self.is_configured():
            return None, "unconfigured"

        candidate_models = [self.model] + [m for m in self.fallback_models if m != self.model]
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json"
            }
        }

        async with httpx.AsyncClient(timeout=timeout) as client:
            for model_name in candidate_models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={self.api_key}"
                try:
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if candidates:
                            raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                            if raw_text:
                                return raw_text, model_name
                    elif resp.status_code in (404, 429, 503):
                        logger.warning(f"Google AI Studio model {model_name} returned {resp.status_code}, trying next model...")
                        continue
                    else:
                        logger.warning(f"Google AI Studio error on {model_name}: {resp.status_code} - {resp.text[:200]}")
                except Exception as e:
                    logger.warning(f"Google AI Studio request error on {model_name}: {e}")
                    continue

        return None, "fallback"

    async def analyze_deal(
        self,
        title: str,
        current_price: float,
        original_price: Optional[float] = None,
        lowest_price: Optional[float] = None,
        highest_price: Optional[float] = None,
        store_count: int = 1,
        currency: str = "USD",
        rating: Optional[float] = None,
        review_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Synthesizes a deep buying dossier using Google AI Studio (Gemini).
        Evaluates discount authenticity, timing recommendations, and pricing anomalies.
        """
        if not self.is_configured():
            discount_pct = 0.0
            if original_price and original_price > current_price:
                discount_pct = round(((original_price - current_price) / original_price) * 100, 1)

            is_at_lowest = lowest_price and current_price <= (lowest_price * 1.02)
            advice = "BUY NOW" if (discount_pct >= 20 or is_at_lowest) else "WAIT"

            return {
                "configured": False,
                "recommendation": advice,
                "verdict": f"Algorithm evaluated {discount_pct}% drop across {store_count} stores. Configure GEMINI_API_KEY for neural LLM reasoning.",
                "confidence_score": 85 if is_at_lowest else 70,
                "is_fake_discount": bool(original_price and highest_price and original_price > highest_price * 1.15),
                "key_takeaways": [
                    f"Current price: {currency} {current_price:.2f}",
                    f"Historical low: {currency} {lowest_price:.2f}" if lowest_price else "First time tracked",
                    f"Active store count: {store_count}",
                ],
                "model_used": "heuristic-fallback"
            }

        prompt = f"""You are PriceHound AI, an expert e-commerce pricing and consumer protection intelligence system.
Analyze the following product deal:

Product: {title}
Current Price: {currency} {current_price:.2f}
Advertised List/Original Price: {currency} {original_price:.2f} if original_price else 'N/A'
90-Day Historical Lowest: {currency} {lowest_price:.2f} if lowest_price else 'N/A'
90-Day Historical Highest: {currency} {highest_price:.2f} if highest_price else 'N/A'
Retailers Tracking This SKU: {store_count}
Customer Rating: {rating} ({review_count} reviews) if rating else 'N/A'

Return ONLY valid JSON matching this schema:
{{
  "recommendation": "BUY NOW" | "WAIT" | "NEUTRAL" | "DON'T BUY",
  "verdict": "2-3 sentences explaining whether this is an authentic price drop, artificial markup, or normal fluctuation",
  "confidence_score": integer 1-100,
  "is_fake_discount": boolean,
  "fake_discount_explanation": "string explaining if advertised list price is inflated above historical high",
  "optimal_target_price": number or null,
  "key_takeaways": ["point 1", "point 2", "point 3"]
}}"""

        raw_text, winning_model = await self._generate_content(prompt, temperature=0.2, timeout=12.0)
        if raw_text:
            try:
                parsed = json.loads(raw_text)
                parsed["configured"] = True
                parsed["model_used"] = winning_model
                return parsed
            except Exception as e:
                logger.error(f"Failed to parse Gemini JSON: {e}")

        # Fallback on network or API failure
        return {
            "configured": True,
            "recommendation": "NEUTRAL",
            "verdict": f"Unable to reach Google AI Studio at this moment. Current price is {currency} {current_price:.2f}.",
            "confidence_score": 60,
            "is_fake_discount": False,
            "key_takeaways": [f"Current price: {currency} {current_price:.2f}"],
            "model_used": "offline-fallback"
        }

    async def parse_smart_search(self, natural_query: str) -> Dict[str, Any]:
        """
        Parses freeform user queries (e.g. 'cheap 4K gaming monitor under 300 with 144Hz')
        into structured database search filters using Gemini.
        """
        if not self.is_configured() or not natural_query or len(natural_query.strip()) < 3:
            return {
                "keywords": natural_query,
                "category": None,
                "max_price": None,
                "min_price": None,
                "parsed_by_ai": False
            }

        prompt = f"""Extract search filters from this shopping query: "{natural_query}"
Return ONLY valid JSON matching this schema:
{{
  "cleaned_keywords": "string with core product keywords",
  "category": "Electronics" | "Footwear" | "Audio" | "Computers" | "Apparel" | "Appliances" | null,
  "min_price": number or null,
  "max_price": number or null,
  "extracted_specs": {{"spec_name": "spec_value"}}
}}"""

        raw_text, _ = await self._generate_content(prompt, temperature=0.1, timeout=8.0)
        if raw_text:
            try:
                parsed = json.loads(raw_text)
                parsed["parsed_by_ai"] = True
                return parsed
            except Exception as e:
                logger.debug(f"Smart search parse error: {e}")

        return {
            "keywords": natural_query,
            "category": None,
            "max_price": None,
            "min_price": None,
            "parsed_by_ai": False
        }


google_ai_studio = GoogleAIStudioService()
