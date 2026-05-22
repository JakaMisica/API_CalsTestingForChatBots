import os
from pathlib import Path
from dotenv import load_dotenv

# Find directory containing the project
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from .env file
ENV_PATH = BASE_DIR / '.env'
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()  # Fallback to default system env or root .env

class KeyPool:
    """Manages a list of API keys for a specific provider, tracking active and exhausted keys."""
    
    def __init__(self, name, keys):
        self.name = name.lower()
        self.keys = [k.strip() for k in keys if k and k.strip()]
        self.current_idx = 0
        self.exhausted_indices = set()
        
    def get_active_key(self):
        """Returns the currently active key, or None if all are exhausted or list is empty."""
        if not self.keys or self.is_exhausted():
            return None
        return self.keys[self.current_idx]
        
    def rotate_key(self):
        """
        Marks the current active key as exhausted and cycles to the next one.
        Returns:
            bool: True if we have another active key, False if all keys are exhausted.
        """
        if not self.keys:
            return False
            
        self.exhausted_indices.add(self.current_idx)
        
        if len(self.exhausted_indices) >= len(self.keys):
            return False
            
        # Rotate index to the next one
        self.current_idx = (self.current_idx + 1) % len(self.keys)
        
        # Cycle until we hit a key that is not exhausted
        attempts = 0
        while self.current_idx in self.exhausted_indices and attempts < len(self.keys):
            self.current_idx = (self.current_idx + 1) % len(self.keys)
            attempts += 1
            
        return not self.is_exhausted()
        
    def is_exhausted(self):
        """Checks if all keys in this pool have been marked exhausted."""
        return len(self.exhausted_indices) >= len(self.keys) or not self.keys

    def get_status_str(self):
        """Returns a string describing key rotation statistics safely."""
        total = len(self.keys)
        if total == 0:
            return "[NOT CONFIGURED]"
        
        active = total - len(self.exhausted_indices)
        current_key = self.get_active_key()
        
        key_suffix = ""
        if current_key:
            key_suffix = f" (Active ends: ...{current_key[-4:] if len(current_key) > 4 else '***'})"
            
        return f"[ENABLED: {active}/{total} keys active]{key_suffix}"


class Config:
    """Security & Configuration settings for the Benchmarking Harness."""
    
    # Comma-separated API Key pools or single keys
    GEMINI_API_KEYS = os.getenv("GEMINI_API_KEYS", os.getenv("GEMINI_API_KEY", ""))
    GROQ_API_KEYS = os.getenv("GROQ_API_KEYS", os.getenv("GROQ_API_KEY", ""))
    XAI_API_KEYS = os.getenv("XAI_API_KEYS", os.getenv("XAI_API_KEY", ""))
    OPENROUTER_API_KEYS = os.getenv("OPENROUTER_API_KEYS", os.getenv("OPENROUTER_API_KEY", ""))
    
    # Cooldown pause delay (seconds) between sequential API requests
    COOLDOWN_DELAY = float(os.getenv("COOLDOWN_DELAY", "3.0"))
    
    # File Paths
    TRACKER_FILE = BASE_DIR / 'progress_tracker.json'
    REPORT_FILE = BASE_DIR / 'adversarial_report.md'
    
    # Instantiated KeyPool pools dictionary
    _pools = {}
    
    @classmethod
    def _parse_keys_list(cls, raw_val):
        """Parses a comma-separated string or a singular key into a list."""
        if not raw_val:
            return []
        if "," in raw_val:
            return [k.strip() for k in raw_val.split(",") if k.strip()]
        return [raw_val.strip()]
        
    @classmethod
    def initialize_pools(cls):
        """Initializes KeyPool managers for each provider."""
        cls._pools = {
            "gemini": KeyPool("gemini", cls._parse_keys_list(cls.GEMINI_API_KEYS)),
            "groq": KeyPool("groq", cls._parse_keys_list(cls.GROQ_API_KEYS)),
            "xai": KeyPool("xai", cls._parse_keys_list(cls.XAI_API_KEYS)),
            "openrouter": KeyPool("openrouter", cls._parse_keys_list(cls.OPENROUTER_API_KEYS))
        }
        
    @classmethod
    def get_key_pool(cls, provider) -> KeyPool:
        """Returns the KeyPool instance for a specific provider."""
        return cls._pools.get(provider.lower())
        
    @classmethod
    def get_active_providers(cls):
        """Returns a list of provider keys that have at least one active key configured."""
        active = []
        for name, pool in cls._pools.items():
            if pool.keys and not pool.is_exhausted():
                active.append(name)
        return active

    @classmethod
    def print_status(cls):
        """Prints loaded configuration details securely (without leaking keys)."""
        print("=" * 60)
        print("          AI ADVERSARIAL BENCHMARKER CONFIGURATION")
        print("=" * 60)
        print(f"Project Directory: {BASE_DIR}")
        print(f"Tracker File:      {cls.TRACKER_FILE}")
        print(f"Report File:       {cls.REPORT_FILE}")
        print(f"Request Cooldown:  {cls.COOLDOWN_DELAY}s")
        print("-" * 60)
        
        configured_count = 0
        for name in ["gemini", "groq", "xai", "openrouter"]:
            pool = cls.get_key_pool(name)
            status = pool.get_status_str()
            if pool.keys:
                configured_count += 1
            print(f"{name.upper():<20}: {status}")
            
        print("-" * 60)
        if configured_count == 0:
            print("WARNING: No API keys configured! Please copy .env.example to .env and configure them.")
        else:
            print(f"Ready with {configured_count} active provider pool(s)!")
        print("=" * 60)

# Initialize key pools automatically when config module loads
Config.initialize_pools()
