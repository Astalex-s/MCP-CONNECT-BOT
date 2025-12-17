import os
from dotenv import load_dotenv

load_dotenv()

# RAWG API Key (опционально, но рекомендуется для работы с API)
RAWG_API_KEY = os.getenv("RAWG_API_KEY", None)

