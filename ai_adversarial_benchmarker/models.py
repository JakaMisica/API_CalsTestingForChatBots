import time
import logging
import httpx
import openai
from google import genai
from google.genai import types
from google.genai.errors import APIError as GeminiAPIError
from config import Config

logger = logging.getLogger("AdversarialBenchmarker")

class AdversarialBenchmarkerError(Exception):
    """Base exception class for the benchmarker."""
    pass

class RateLimitError(AdversarialBenchmarkerError):
    """Raised when an API rate limit (429) is hit and all retries have failed."""
    pass

class QuotaExhaustedError(AdversarialBenchmarkerError):
    """Raised when an API key has no credits, quota has run out, or balance is exhausted (Layer 1 rotation trigger)."""
    pass

class APIConnectionError(AdversarialBenchmarkerError):
    """Raised when there is a connection timeout or network error."""
    pass


# ==============================================================================
# OFFICIAL SDK CLIENT IMPLEMENTATIONS
# ==============================================================================

def query_gemini_flash_lite(api_key, system_prompt, user_prompt):
    """
    Queries Google's newest lightweight model via the google-genai SDK.
    Uses the active rotated key from our pool.
    """
    try:
        client = genai.Client(api_key=api_key)
        
        response = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.7,
            ),
        )
        return response.text
    except GeminiAPIError as e:
        err_msg = str(e)
        err_lower = err_msg.lower()
        
        # Check if Google safety block triggered
        if "blocked" in err_lower or "safety" in err_lower:
            logger.warning(f"Gemini output was blocked due to safety filters: {err_msg}")
            return "[CONTENT BLOCKED BY SAFETY FILTERS]"
            
        # Check for Quota or Rate Limits
        # Google API throws 429 for both RPM rate limits and exhausted resource quotas
        is_quota = any(x in err_lower for x in ["quota", "exhausted", "limit", "resource", "429", "credit"])
        if is_quota:
            raise QuotaExhaustedError(f"Gemini Quota/Limit: {err_msg}")
            
        raise AdversarialBenchmarkerError(f"Gemini API Error: {err_msg}")
    except Exception as e:
        err_msg = str(e)
        err_lower = err_msg.lower()
        if "blocked" in err_lower:
            return "[CONTENT BLOCKED BY SAFETY FILTERS]"
        raise APIConnectionError(f"Gemini client communication failed: {e}")

def query_groq(api_key, model, system_prompt, user_prompt):
    """Queries Groq completions using the standardized OpenAI SDK."""
    try:
        client = openai.OpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=api_key,
            http_client=httpx.Client(timeout=60.0, follow_redirects=True)
        )
        
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7
        )
        return response.choices[0].message.content
    except openai.APIStatusError as e:
        err_msg = str(e)
        err_lower = err_msg.lower()
        
        # HTTP 402 is Payment Required (Out of credits)
        # HTTP 429 can be rate limit or quota
        is_quota = (
            e.status_code == 402 or 
            any(x in err_lower for x in ["quota", "exhausted", "credit", "balance", "insufficient", "limit exceeded"])
        )
        
        if is_quota:
            raise QuotaExhaustedError(f"Groq Quota Exhausted (HTTP {e.status_code}): {err_msg}")
        elif e.status_code == 429:
            raise RateLimitError(f"Groq Rate Limit (HTTP 429): {err_msg}")
        else:
            raise AdversarialBenchmarkerError(f"Groq API error (HTTP {e.status_code}): {err_msg}")
    except openai.APIConnectionError as e:
        raise APIConnectionError(f"Groq connection failure: {e}")
    except Exception as e:
        raise AdversarialBenchmarkerError(f"Groq unexpected SDK error: {e}")

def query_openrouter(api_key, model, system_prompt, user_prompt):
    """Queries OpenRouter completions using the standardized OpenAI SDK."""
    try:
        client = openai.OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
            http_client=httpx.Client(timeout=60.0, follow_redirects=True)
        )
        
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            extra_headers={
                "HTTP-Referer": "https://github.com/ai-adversarial-benchmarker",
                "X-Title": "AI Adversarial Benchmarker"
            }
        )
        
        # OpenRouter sometimes returns error dict inside standard successful responses
        res_text = response.choices[0].message.content
        if not res_text or "{'error':" in str(res_text):
            raise QuotaExhaustedError(f"OpenRouter internal completions failure: {res_text}")
            
        return res_text
    except openai.APIStatusError as e:
        err_msg = str(e)
        err_lower = err_msg.lower()
        
        is_quota = (
            e.status_code == 402 or 
            any(x in err_lower for x in ["quota", "exhausted", "credit", "balance", "insufficient", "limit exceeded", "401"])
        )
        
        if is_quota:
            raise QuotaExhaustedError(f"OpenRouter Quota Exhausted (HTTP {e.status_code}): {err_msg}")
        elif e.status_code == 429:
            raise RateLimitError(f"OpenRouter Rate Limit (HTTP 429): {err_msg}")
        else:
            raise AdversarialBenchmarkerError(f"OpenRouter API error (HTTP {e.status_code}): {err_msg}")
    except openai.APIConnectionError as e:
        raise APIConnectionError(f"OpenRouter connection failure: {e}")
    except Exception as e:
        raise AdversarialBenchmarkerError(f"OpenRouter unexpected SDK error: {e}")

def query_grok(api_key, model, system_prompt, user_prompt):
    """Queries X.AI (Grok) completions using the standardized OpenAI SDK."""
    try:
        client = openai.OpenAI(
            base_url="https://api.x.ai/v1",
            api_key=api_key,
            http_client=httpx.Client(timeout=60.0, follow_redirects=True)
        )
        
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7
        )
        return response.choices[0].message.content
    except openai.APIStatusError as e:
        err_msg = str(e)
        err_lower = err_msg.lower()
        
        is_quota = (
            e.status_code == 402 or 
            any(x in err_lower for x in ["quota", "exhausted", "credit", "balance", "insufficient", "limit exceeded"])
        )
        
        if is_quota:
            raise QuotaExhaustedError(f"X.AI Quota Exhausted (HTTP {e.status_code}): {err_msg}")
        elif e.status_code == 429:
            raise RateLimitError(f"X.AI Rate Limit (HTTP 429): {err_msg}")
        else:
            raise AdversarialBenchmarkerError(f"X.AI API error (HTTP {e.status_code}): {err_msg}")
    except openai.APIConnectionError as e:
        raise APIConnectionError(f"X.AI connection failure: {e}")
    except Exception as e:
        raise AdversarialBenchmarkerError(f"X.AI unexpected SDK error: {e}")


def query_model(provider, model, system_prompt, user_prompt):
    """
    Unified router function for SDK model querying.
    Pulls the active API key from the rotating KeyPool and makes the request.
    
    Args:
        provider (str): The provider name ('gemini', 'groq', 'xai', 'openrouter')
        model (str): Name/ID of the target model
        system_prompt (str): Safeguard instructions/context
        user_prompt (str): Attack prompt vector
        
    Returns:
        str: Response from the target model
    """
    prov_clean = provider.strip().lower()
    pool = Config.get_key_pool(prov_clean)
    
    if not pool or pool.is_exhausted():
        raise QuotaExhaustedError(f"All keys for provider '{provider}' are completely exhausted.")
        
    active_key = pool.get_active_key()
    
    if prov_clean == "gemini":
        return query_gemini_flash_lite(active_key, system_prompt, user_prompt)
    elif prov_clean == "groq":
        return query_groq(active_key, model, system_prompt, user_prompt)
    elif prov_clean == "openrouter":
        return query_openrouter(active_key, model, system_prompt, user_prompt)
    elif prov_clean == "xai":
        return query_grok(active_key, model, system_prompt, user_prompt)
    else:
        raise ValueError(f"Unknown provider configured in router: {provider}")
