# MCP Connect - Проект с MCP Server и Telegram Bot

Полнофункциональный проект, состоящий из MCP сервера для управления товарами и Telegram бота, который взаимодействует с сервером через OpenAI API. Проект включает интеграцию с внешними API для работы с криптовалютами, играми и переводами.

## Структура проекта

```
MCP_CONNECT/
├── mcp_server/              # MCP Server
│   ├── server.py           # Основной файл сервера (FastAPI)
│   ├── db.py               # Работа с SQLite базой данных
│   ├── tools.py            # MCP инструменты
│   ├── external_apis.py    # Интеграция с внешними API (криптовалюты, игры, переводы)
│   ├── config.py           # Конфигурация (загрузка .env)
│   ├── logger_config.py   # Настройка логирования
│   ├── requirements.txt    # Зависимости сервера
│   ├── products.db         # База данных (создается автоматически)
│   └── logs/               # Директория с логами (создается автоматически)
│       └── mcp_server.log
│
├── telegram_bot/           # Telegram Bot
│   ├── bot.py              # Основной файл бота
│   ├── config.py           # Конфигурация (загрузка .env)
│   ├── mcp_client.py       # Клиент для MCP сервера
│   ├── conversation_history.py # Управление историей диалогов
│   ├── logger_config.py    # Настройка логирования
│   ├── requirements.txt    # Зависимости бота
│   ├── conversation_history.db # База данных истории диалогов (создается автоматически)
│   └── logs/               # Директория с логами (создается автоматически)
│       └── telegram_bot.log
│
├── .env                    # Файл с переменными окружения (создайте из env.example)
├── env.example            # Пример файла с переменными окружения
├── .gitignore            # Игнорируемые файлы Git
└── README.md             # Документация проекта
```

## Возможности

### MCP Server (product-mcp)

- **База данных SQLite3** с таблицей товаров
  - Поля: `id`, `name`, `category`, `price`, `quantity` (количество на складе)
  - Автоматическая миграция при добавлении новых полей
- **Автоматическое заполнение** 100 тестовыми товарами при первом запуске
  - Случайные категории, цены, названия и количество (0-100)
- **9 MCP инструментов**:
  
  **Работа с товарами:**
  - `list_products()` - получить список всех товаров
  - `find_product(name)` - найти товары по названию (частичное совпадение)
  - `get_product_by_id(product_id)` - получить товар по ID
  - `find_similar_products(name, category?, limit?)` - найти похожие товары по названию и категории
  - `add_product(name, category, price, quantity?)` - добавить новый товар с количеством
  
  **Утилиты:**
  - `calculate(expression)` - безопасный калькулятор (AST вместо eval)
  
  **Внешние API:**
  - `get_crypto_price(crypto_id, vs_currency?)` - получить цену криптовалюты через CoinGecko API
  - `search_games(query, page_size?)` - поиск игр через RAWG API
  - `translate_text(text, source_lang?, target_lang?)` - перевод текста через MyMemory/LibreTranslate API

### Telegram Bot

- Интеграция с **OpenAI GPT-4o-mini**
- Подключение к MCP серверу через HTTP
- **Понимание естественного языка** - бот понимает запросы на русском языке
- **Автоматический выбор нужных инструментов** - OpenAI решает, какой инструмент использовать
- **Память диалога** - бот помнит предыдущие сообщения (до 20 последних)
- **Красивое форматирование ответов** с эмодзи и структурированным выводом
- **Обработка ошибок** с понятными сообщениями пользователю
- **Оптимизация производительности** - ограничение истории, таймауты, retry логика

## Установка и запуск

### Требования

- Python 3.8 или выше
- Telegram Bot Token (получите у [@BotFather](https://t.me/BotFather))
- OpenAI API Key (получите на [platform.openai.com](https://platform.openai.com/api-keys))
- RAWG API Key (опционально, но рекомендуется для поиска игр) - получите на [rawg.io/apidocs](https://rawg.io/apidocs)

### Шаг 1: Клонирование и настройка

1. Скопируйте `env.example` в `.env`:
   ```bash
   # Windows (PowerShell)
   Copy-Item env.example .env
   
   # Linux/Mac
   cp env.example .env
   ```

2. Откройте `.env` и заполните необходимые переменные:
   ```env
   # Обязательные
   TELEGRAM_API_TOKEN=ваш_токен_бота
   OPENAI_API_KEY=ваш_openai_ключ
   
   # Опциональные
   MCP_SERVER_URL=http://localhost:8000
   RAWG_API_KEY=ваш_rawg_ключ  # Опционально, но рекомендуется для поиска игр
   ```

### Шаг 2: Установка зависимостей MCP Server

```bash
cd mcp_server
pip install -r requirements.txt
```

Зависимости:
- `fastapi` - веб-фреймворк
- `uvicorn` - ASGI сервер
- `pydantic` - валидация данных
- `requests` - HTTP клиент для внешних API
- `python-dotenv` - загрузка переменных окружения

### Шаг 3: Установка зависимостей Telegram Bot

```bash
cd telegram_bot
pip install -r requirements.txt
```

Зависимости:
- `python-telegram-bot` - библиотека для работы с Telegram Bot API
- `openai` - клиент для OpenAI API
- `requests` - HTTP клиент для MCP сервера
- `python-dotenv` - загрузка переменных окружения

### Шаг 4: Запуск MCP Server

В первом терминале:

```bash
cd mcp_server
python server.py
```

Сервер запустится на `http://localhost:8000`

При первом запуске автоматически:
- Создастся база данных `products.db`
- Создастся таблица `products` с полями: id, name, category, price, quantity
- Добавится 100 тестовых товаров со случайными данными

### Шаг 5: Запуск Telegram Bot

Во втором терминале:

```bash
cd telegram_bot
python bot.py
```

Бот запустится и будет готов к работе!

**Примечание:** Бот автоматически проверит доступность MCP сервера при запуске и загрузит список доступных инструментов.

## Использование

### Команды бота

Бот поддерживает как естественный язык, так и прямые команды:

#### Прямые команды:

- `/start` - приветственное сообщение и инструкции
- `/products` - показать список всех товаров (первые 20)
- `/find <название>` - найти товары по названию
- `/product_id <id>` - найти товар по ID
- `/similar <название> [категория]` - найти похожие товары
- `/clear` - очистить историю диалога

#### Примеры запросов на естественном языке:

**Работа с товарами:**
- "покажи все товары"
- "список товаров"
- "найди чай"
- "покажи товар с ID 5"
- "найди похожие товары на смартфон"
- "добавь товар яблоки 120 фрукт 50" (название, цена, категория, количество)

**Криптовалюты:**
- "цена биткоина"
- "сколько стоит ethereum в рублях"
- "курс dogecoin"

**Игры:**
- "найди игру Minecraft"
- "поиск игр GTA"
- "найди информацию об игре Cyberpunk"

**Переводы:**
- "переведи Hello на русский"
- "translate привет на английский"
- "переведи текст: Bonjour"

**Вычисления:**
- "посчитай 25 * 4 + 10"
- "сколько будет 100 / 4?"
- "вычисли 2 в степени 8"

## MCP Инструменты

### Работа с товарами

#### `list_products()`
Возвращает список всех товаров из базы данных.

**Пример:**
```json
{
  "name": "list_products",
  "arguments": {}
}
```

#### `find_product(name: string)`
Находит товары по частичному совпадению названия.

**Пример:**
```json
{
  "name": "find_product",
  "arguments": {
    "name": "чай"
  }
}
```

#### `get_product_by_id(product_id: integer)`
Получает товар по его уникальному ID.

**Пример:**
```json
{
  "name": "get_product_by_id",
  "arguments": {
    "product_id": 5
  }
}
```

#### `find_similar_products(name: string, category?: string, limit?: integer)`
Находит похожие товары по названию, опционально фильтрует по категории.

**Пример:**
```json
{
  "name": "find_similar_products",
  "arguments": {
    "name": "чай",
    "category": "Электроника",
    "limit": 10
  }
}
```

#### `add_product(name: string, category: string, price: number, quantity?: integer)`
Добавляет новый товар в базу данных.

**Пример:**
```json
{
  "name": "add_product",
  "arguments": {
    "name": "Яблоки",
    "category": "Фрукты",
    "price": 120.50,
    "quantity": 50
  }
}
```

### Утилиты

#### `calculate(expression: string)`
Безопасный калькулятор для вычисления математических выражений.

**Поддерживаемые операции:** `+`, `-`, `*`, `/`, `**` (степень), `%` (остаток), `//` (целочисленное деление)

**Пример:**
```json
{
  "name": "calculate",
  "arguments": {
    "expression": "25 * 4 + 10"
  }
}
```

### Внешние API

#### `get_crypto_price(crypto_id: string, vs_currency?: string)`
Получает текущую стоимость криптовалюты через CoinGecko API (бесплатный, без ключа).

**Поддерживаемые криптовалюты:** bitcoin, ethereum, dogecoin, binancecoin, cardano, solana и др.

**Валюты:** usd (по умолчанию), eur, rub, btc и др.

**Пример:**
```json
{
  "name": "get_crypto_price",
  "arguments": {
    "crypto_id": "bitcoin",
    "vs_currency": "rub"
  }
}
```

**Возвращает:** цену, изменение за 24 часа, рыночную капитализацию

#### `search_games(query: string, page_size?: integer)`
Поиск игр через RAWG API. Требует бесплатный API ключ (получите на [rawg.io/apidocs](https://rawg.io/apidocs)).

**Пример:**
```json
{
  "name": "search_games",
  "arguments": {
    "query": "Minecraft",
    "page_size": 10
  }
}
```

**Возвращает:** название, дату выхода, рейтинг, платформы, жанры

#### `translate_text(text: string, source_lang?: string, target_lang?: string)`
Переводит текст через MyMemory/LibreTranslate API (бесплатный, без ключа).

**Поддерживаемые языки:** en, ru, es, fr, de, it, pt, zh, ja, ko, ar, auto (автоопределение)

**Пример:**
```json
{
  "name": "translate_text",
  "arguments": {
    "text": "Hello",
    "source_lang": "auto",
    "target_lang": "ru"
  }
}
```

## API Endpoints MCP Server

- `GET /` - информация о сервере
- `GET /tools` - список доступных инструментов (JSON схема)
- `POST /tools/call` - вызов инструмента
- `GET /health` - проверка здоровья сервера

### Пример вызова инструмента:

```bash
curl -X POST http://localhost:8000/tools/call \
  -H "Content-Type: application/json" \
  -d '{
    "name": "list_products",
    "arguments": {}
  }'
```

### Пример ответа:

```json
{
  "success": true,
  "result": [
    {
      "id": 1,
      "name": "Смартфон 1",
      "category": "Электроника",
      "price": 25000.0,
      "quantity": 45
    }
  ],
  "message": "Найдено товаров: 1"
}
```

## Технологии

- **MCP Server**: 
  - FastAPI - современный веб-фреймворк
  - SQLite3 - легковесная база данных
  - Python AST - безопасный калькулятор (без eval)
  - Requests - HTTP клиент для внешних API
  - Python-dotenv - управление переменными окружения

- **Telegram Bot**: 
  - python-telegram-bot - библиотека для Telegram Bot API
  - OpenAI API - интеграция с GPT-4o-mini для понимания естественного языка
  - Requests - HTTP клиент для MCP сервера
  - SQLite3 - хранение истории диалогов

- **Внешние API**:
  - CoinGecko API - цены криптовалют (бесплатный, без ключа)
  - RAWG API - база данных игр (требует бесплатный ключ)
  - MyMemory API - перевод текста (бесплатный, без ключа)
  - LibreTranslate API - альтернативный API для перевода (бесплатный, без ключа)

## Логирование

Проект включает полноценную систему логирования для отслеживания работы сервера и бота.

### Особенности логирования:

- **Автоматическое создание директорий** `logs/` в каждой компоненте
- **Ротация логов** - файлы автоматически ротируются при достижении 10 МБ (сохраняется 5 бэкапов)
- **Двойной вывод** - логи записываются в файл и выводятся в консоль
- **Детальное логирование**:
  - Все HTTP запросы к MCP серверу
  - Вызовы инструментов с параметрами
  - Ошибки с полным стеком вызовов
  - Сообщения пользователей в Telegram боте
  - Запросы к OpenAI API
  - Работа с базой данных
  - Запросы к внешним API

### Расположение логов:

- **MCP Server**: `mcp_server/logs/mcp_server.log`
- **Telegram Bot**: `telegram_bot/logs/telegram_bot.log`

### Уровни логирования:

- **DEBUG** - детальная отладочная информация
- **INFO** - информационные сообщения о работе системы
- **WARNING** - предупреждения (например, недоступность сервера, пропущенные сообщения)
- **ERROR** - ошибки выполнения с полным стеком
- **CRITICAL** - критические ошибки, приводящие к остановке

### Пример использования логов для отладки:

```bash
# Просмотр последних записей логов MCP сервера
tail -f mcp_server/logs/mcp_server.log

# Поиск ошибок в логах бота
grep ERROR telegram_bot/logs/telegram_bot.log

# Мониторинг в реальном времени
tail -f telegram_bot/logs/telegram_bot.log mcp_server/logs/mcp_server.log

# Windows PowerShell
Get-Content telegram_bot/logs/telegram_bot.log -Tail 50 -Wait
```

## Память диалога

Бот сохраняет историю диалога для каждого пользователя в базе данных SQLite (`conversation_history.db`).

### Особенности:

- **Автоматическое сохранение** всех сообщений пользователя и ответов бота
- **Контекстные ответы** - бот помнит предыдущие сообщения (до 20 последних)
- **Ограничение истории** - автоматическая очистка старых сообщений
- **Команда `/clear`** - очистка истории диалога для конкретного пользователя

### Структура истории:

- Сообщения пользователя (`role: user`)
- Ответы ассистента (`role: assistant`)
- Результаты инструментов (`role: tool`)
- Метаданные для восстановления структуры tool_calls

## Оптимизация производительности

Проект включает несколько оптимизаций для уменьшения таймаутов и улучшения производительности:

### Бот:

- **Таймауты OpenAI API**: 30 секунд, максимум 2 попытки
- **Ограничение истории**: последние 10 сообщений для первого запроса, 14 для второго
- **Ограничение размера ответов**: max_tokens для OpenAI
- **Оптимизация форматирования**: ограничение количества товаров в списках (15-20)
- **Ограничение размера сообщений**: обрезка при превышении 3500 символов
- **Retry логика**: до 3 попыток при ошибках подключения к Telegram API

### Сервер:

- **Таймауты для внешних API**: 10 секунд
- **Fallback механизмы**: альтернативные API для перевода
- **Обработка ошибок**: понятные сообщения об ошибках

## Безопасность

- **Калькулятор** использует AST вместо `eval()` для безопасного вычисления выражений
- **Поддерживаются только математические операции** (+, -, *, /, **, %, //)
- **Валидация данных** - все пользовательские данные проверяются перед использованием
- **Обработка ошибок** - все ошибки логируются и обрабатываются безопасно
- **Переменные окружения** - все секретные ключи хранятся в `.env` файле

## Устранение неполадок

### Бот не отвечает

1. Проверьте, что MCP сервер запущен и доступен на `http://localhost:8000`
2. Убедитесь, что переменные окружения в `.env` заполнены правильно
3. Проверьте логи бота на наличие ошибок:
   ```bash
   tail -n 50 telegram_bot/logs/telegram_bot.log
   ```
4. Проверьте логи MCP сервера:
   ```bash
   tail -n 50 mcp_server/logs/mcp_server.log
   ```

### Ошибка подключения к MCP серверу

1. Убедитесь, что сервер запущен на порту 8000
2. Проверьте `MCP_SERVER_URL` в `.env`
3. Проверьте, что порт 8000 не занят другим приложением
4. Проверьте логи сервера на наличие ошибок

### Ошибка OpenAI API

1. Проверьте правильность `OPENAI_API_KEY`
2. Убедитесь, что у вас есть доступ к API и есть баланс
3. Проверьте лимиты API на платформе OpenAI
4. Если ошибка "unsupported_country_region_territory":
   - Используйте VPN для доступа к OpenAI API
   - Используйте прокси-сервер
   - Бот может работать напрямую с базой данных через команды (`/products`, `/find`)

### Ошибка RAWG API (401 Unauthorized)

1. Получите бесплатный API ключ на [rawg.io/apidocs](https://rawg.io/apidocs)
2. Добавьте ключ в `.env` файл:
   ```
   RAWG_API_KEY=ваш_ключ
   ```
3. Перезапустите MCP сервер

### Ошибка перевода текста

1. Функция автоматически пробует несколько API (MyMemory, LibreTranslate)
2. Если все API недоступны, проверьте интернет-соединение
3. Проверьте логи сервера для деталей ошибки

### Таймауты при работе бота

1. Проверьте интернет-соединение
2. Убедитесь, что OpenAI API доступен в вашем регионе
3. Проверьте логи на наличие проблем с сетью
4. Бот автоматически повторяет попытки при таймаутах

## Переменные окружения

### Обязательные:

- `TELEGRAM_API_TOKEN` - токен Telegram бота (получите у @BotFather)
- `OPENAI_API_KEY` - ключ OpenAI API (получите на platform.openai.com)

### Опциональные:

- `MCP_SERVER_URL` - URL MCP сервера (по умолчанию: `http://localhost:8000`)
- `RAWG_API_KEY` - ключ RAWG API для поиска игр (получите на rawg.io/apidocs)

## Структура базы данных

### Таблица `products`:

```sql
CREATE TABLE products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0
)
```

### Таблица `conversation_history` (Telegram Bot):

```sql
CREATE TABLE conversation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    metadata TEXT
)
```

## Лицензия

Проект создан в образовательных целях.

## Дополнительная информация

- **CoinGecko API**: [coingecko.com/api](https://www.coingecko.com/api)
- **RAWG API**: [rawg.io/apidocs](https://rawg.io/apidocs)
- **MyMemory API**: [mymemory.translated.net](https://mymemory.translated.net/)
- **LibreTranslate**: [libretranslate.com](https://libretranslate.com/)
