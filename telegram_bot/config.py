import os
from dotenv import load_dotenv

load_dotenv()

# Telegram Bot Token
TELEGRAM_API_TOKEN = os.getenv("TELEGRAM_API_TOKEN")

# OpenAI API Key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# MCP Server URL
MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://localhost:8000")

# Проверка обязательных переменных
if not TELEGRAM_API_TOKEN:
    raise ValueError("TELEGRAM_API_TOKEN не установлен в .env файле")

if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY не установлен в .env файле")

