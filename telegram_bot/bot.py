import asyncio
import json
import re
import time
from typing import Dict, Any, List
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.error import TimedOut, NetworkError
from openai import OpenAI
from openai import APIError, APIConnectionError, APITimeoutError, PermissionDeniedError, RateLimitError
from config import TELEGRAM_API_TOKEN, OPENAI_API_KEY
from mcp_client import MCPClient
from logger_config import setup_logger
from conversation_history import ConversationHistory

# Настройка логирования
logger = setup_logger()

# Инициализация OpenAI клиента с таймаутами
openai_client = OpenAI(
    api_key=OPENAI_API_KEY,
    timeout=30.0,  # Таймаут 30 секунд для всех запросов
    max_retries=2   # Максимум 2 попытки при ошибках
)

# Инициализация MCP клиента
mcp_client = MCPClient()

# Инициализация истории диалогов
conversation_history = ConversationHistory()

# Получаем список доступных инструментов при запуске
AVAILABLE_TOOLS = []


def get_available_tools():
    """Получить список доступных MCP инструментов"""
    global AVAILABLE_TOOLS
    logger.info("Загрузка списка доступных инструментов из MCP сервера")
    AVAILABLE_TOOLS = mcp_client.list_tools()
    logger.info(f"Загружено инструментов: {len(AVAILABLE_TOOLS)}")
    return AVAILABLE_TOOLS


def format_tools_for_openai() -> List[Dict]:
    """Форматировать инструменты для OpenAI API"""
    tools = []
    for tool in AVAILABLE_TOOLS:
        tools.append({
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["inputSchema"]
            }
        })
    return tools


async def process_user_message(user_message: str, user_id: int = None, username: str = None) -> str:
    """Обработать сообщение пользователя с использованием OpenAI и MCP инструментов"""
    logger.info(f"Обработка сообщения от пользователя (ID: {user_id}, username: {username}): {user_message[:100]}")
    
    # Сохраняем сообщение пользователя в историю
    if user_id:
        conversation_history.add_message(user_id, "user", user_message)
    
    # Форматируем инструменты для OpenAI
    tools = format_tools_for_openai()
    logger.debug(f"Доступно инструментов для OpenAI: {len(tools)}")
    
    # Системный промпт
    system_prompt = """Ты полезный помощник для работы с базой данных товаров и внешними API.
Ты можешь использовать доступные инструменты для:
- Просмотра списка товаров
- Поиска товаров по названию
- Поиска товара по ID
- Поиска похожих товаров
- Добавления новых товаров (с указанием количества на складе)
- Вычисления математических выражений
- Получения стоимости криптовалют (Bitcoin, Ethereum и др.)
- Поиска игр через RAWG API
- Перевода текста на разные языки

Каждый товар имеет следующие поля: название, категория, цена и количество на складе.

Отвечай на русском языке дружелюбно и структурированно.
Если пользователь просит показать товары, используй инструмент list_products.
Если пользователь ищет товар по названию, используй find_product.
Если пользователь ищет товар по ID (например, "товар с ID 5"), используй get_product_by_id.
Если пользователь просит найти похожие товары (например, "похожие на чай"), используй find_similar_products.
Если пользователь хочет добавить товар, используй add_product с правильными параметрами (name, category, price, quantity).
Если пользователь просит что-то вычислить, используй calculate.
Если пользователь спрашивает о цене криптовалюты (Bitcoin, Ethereum и др.), используй get_crypto_price.
Если пользователь ищет игру или информацию об играх, используй search_games.
Если пользователь просит перевести текст, используй translate_text.

Всегда используй инструменты, когда это необходимо для ответа на вопрос пользователя.
При отображении товаров всегда показывай количество на складе."""
    
    try:
        # Загружаем историю диалога пользователя
        history_messages = []
        if user_id:
            history_messages = conversation_history.get_history(user_id)
            logger.debug(f"Загружено {len(history_messages)} сообщений из истории для user_id={user_id}")
        
        # Первый запрос к OpenAI
        logger.debug("Отправка запроса к OpenAI API")
        messages = [{"role": "system", "content": system_prompt}]
        
        # Добавляем историю диалога (исключая системные сообщения)
        # Важно: tool messages должны идти сразу после assistant messages с tool_calls
        if history_messages:
            i = 0
            while i < len(history_messages):
                msg = history_messages[i]
                
                # Пропускаем системные сообщения из истории (они уже есть в system_prompt)
                if msg.get("role") == "system":
                    i += 1
                    continue
                
                # Восстанавливаем структуру сообщения для OpenAI
                message_dict = {"role": msg["role"], "content": msg["content"]}
                
                # Если это assistant message с tool calls в метаданных
                if msg.get("role") == "assistant" and msg.get("metadata"):
                    metadata = msg.get("metadata", {})
                    tool_calls_info = metadata.get("tool_calls")
                    if tool_calls_info:
                        # Восстанавливаем tool_calls структуру
                        tool_calls = []
                        for tc_info in tool_calls_info:
                            tool_calls.append({
                                "id": tc_info.get("id"),
                                "type": "function",
                                "function": {
                                    "name": tc_info.get("name"),
                                    "arguments": tc_info.get("arguments", "{}")
                                }
                            })
                        message_dict["tool_calls"] = tool_calls
                        messages.append(message_dict)
                        
                        # Теперь добавляем все следующие tool messages, которые относятся к этим tool_calls
                        i += 1
                        tool_call_ids = {tc.get("id") for tc in tool_calls}
                        while i < len(history_messages):
                            next_msg = history_messages[i]
                            if (next_msg.get("role") == "tool" and 
                                next_msg.get("tool_call_id") in tool_call_ids):
                                tool_msg_dict = {
                                    "role": "tool",
                                    "content": next_msg["content"],
                                    "tool_call_id": next_msg["tool_call_id"]
                                }
                                messages.append(tool_msg_dict)
                                i += 1
                            else:
                                break
                        continue
                
                # Если это tool message, проверяем, есть ли предшествующий assistant с tool_calls
                if msg.get("role") == "tool":
                    # Проверяем, был ли предыдущий message assistant с tool_calls
                    if messages and messages[-1].get("role") == "assistant" and messages[-1].get("tool_calls"):
                        # Это нормальный tool message после assistant с tool_calls
                        tool_msg_dict = {
                            "role": "tool",
                            "content": msg["content"]
                        }
                        if "tool_call_id" in msg:
                            tool_msg_dict["tool_call_id"] = msg["tool_call_id"]
                        messages.append(tool_msg_dict)
                    else:
                        # Пропускаем tool message без предшествующего assistant с tool_calls
                        # Это может быть из старой истории, где структура была нарушена
                        logger.warning(f"Пропущен tool message без предшествующего assistant с tool_calls: {msg.get('content', '')[:50]}")
                elif msg.get("role") == "assistant":
                    # Assistant message без tool_calls (обычный ответ)
                    messages.append(message_dict)
                else:
                    # Обычное сообщение (user)
                    messages.append(message_dict)
                
                i += 1
        
        # Добавляем текущее сообщение пользователя
        messages.append({"role": "user", "content": user_message})
        
        try:
            # Проверяем и исправляем структуру сообщений перед отправкой
            # Tool сообщения должны идти сразу после assistant с tool_calls
            # И все tool_call_id должны иметь ответы
            cleaned_messages = [messages[0]]  # system message
            i = 1
            while i < len(messages):
                msg = messages[i]
                
                # Если это assistant с tool_calls, проверяем, что все tool_call_id имеют ответы
                if msg.get("role") == "assistant" and msg.get("tool_calls"):
                    tool_calls = msg.get("tool_calls", [])
                    tool_call_ids = {tc.get("id") for tc in tool_calls if tc.get("id")}
                    
                    # Собираем все следующие tool сообщения для этого assistant
                    tool_responses = {}
                    j = i + 1
                    while j < len(messages) and messages[j].get("role") == "tool":
                        tool_msg = messages[j]
                        tool_call_id = tool_msg.get("tool_call_id")
                        if tool_call_id and tool_call_id in tool_call_ids:
                            tool_responses[tool_call_id] = tool_msg
                        j += 1
                    
                    # Проверяем, что все tool_call_id имеют ответы
                    missing_ids = tool_call_ids - set(tool_responses.keys())
                    if missing_ids:
                        # Есть tool_call_id без ответов - удаляем tool_calls из сообщения
                        logger.warning(f"Assistant сообщение имеет tool_calls без ответов: {missing_ids}. Удаляем tool_calls.")
                        msg_without_tool_calls = msg.copy()
                        msg_without_tool_calls.pop("tool_calls", None)
                        cleaned_messages.append(msg_without_tool_calls)
                        # Пропускаем все tool сообщения для этого assistant
                        i = j
                        continue
                    else:
                        # Все tool_call_id имеют ответы - добавляем assistant и все tool ответы
                        cleaned_messages.append(msg)
                        for tool_call_id in tool_call_ids:
                            if tool_call_id in tool_responses:
                                cleaned_messages.append(tool_responses[tool_call_id])
                        i = j
                        continue
                
                # Если это tool сообщение, проверяем предыдущее сообщение
                elif msg.get("role") == "tool":
                    prev_msg = cleaned_messages[-1] if cleaned_messages else None
                    if prev_msg and prev_msg.get("role") == "assistant" and prev_msg.get("tool_calls"):
                        # Правильная структура - добавляем tool сообщение
                        cleaned_messages.append(msg)
                    else:
                        # Tool без предшествующего assistant с tool_calls - пропускаем
                        logger.warning(f"Пропущен tool message без предшествующего assistant с tool_calls: {msg.get('content', '')[:50]}")
                else:
                    # Обычное сообщение - добавляем
                    cleaned_messages.append(msg)
                
                i += 1
            
            messages = cleaned_messages
            
            # Ограничиваем размер истории для оптимизации
            # Берем только последние 10 сообщений + системный промпт
            if len(messages) > 11:  # system + 10 последних сообщений
                system_msg = messages[0]
                rest_messages = messages[1:]
                
                # Берем последние 10, но проверяем целостность tool_calls
                limited = []
                i = len(rest_messages) - 1
                count = 0
                
                while i >= 0 and count < 10:
                    msg = rest_messages[i]
                    if msg.get("role") == "tool":
                        # Для tool сообщения нужно найти предшествующий assistant
                        j = i - 1
                        found = False
                        while j >= 0:
                            if rest_messages[j].get("role") == "assistant" and rest_messages[j].get("tool_calls"):
                                # Добавляем пару
                                limited.insert(0, rest_messages[j])
                                limited.insert(1, msg)
                                count += 2
                                i = j - 1
                                found = True
                                break
                            j -= 1
                        if not found:
                            i -= 1  # Пропускаем tool без assistant
                    else:
                        limited.insert(0, msg)
                        count += 1
                        i -= 1
                
                messages = [system_msg] + limited
                logger.debug(f"История диалога ограничена до {len(messages)} сообщений")
            
            response = openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                tools=tools if tools else None,
                tool_choice="auto",
                temperature=0.7,
                max_tokens=1000  # Ограничиваем размер ответа
            )
            logger.debug("Получен ответ от OpenAI API")
        except PermissionDeniedError as e:
            # Проверяем код ошибки
            error_body = getattr(e, 'body', {}) or {}
            error_code = error_body.get('error', {}).get('code', '') if isinstance(error_body, dict) else ''
            
            if error_code == 'unsupported_country_region_territory':
                error_msg = (
                    "❌ OpenAI API недоступен в вашем регионе.\n\n"
                    "Возможные решения:\n"
                    "• Используйте VPN для доступа к OpenAI API\n"
                    "• Используйте прокси-сервер\n"
                    "• Обратитесь к администратору для настройки прокси\n\n"
                    "Бот может работать напрямую с базой данных без OpenAI. "
                    "Попробуйте использовать команды напрямую, например:\n"
                    "• /products - список товаров\n"
                    "• /find <название> - поиск товара"
                )
                logger.error(f"Географическое ограничение OpenAI API: {str(e)}")
                return error_msg
            else:
                error_msg = (
                    f"❌ Ошибка доступа к OpenAI API: {error_body.get('error', {}).get('message', str(e)) if isinstance(error_body, dict) else str(e)}\n\n"
                    "Проверьте настройки API ключа и доступ к сервису."
                )
                logger.error(f"Ошибка доступа к OpenAI API: {str(e)}", exc_info=True)
                return error_msg
        except RateLimitError as e:
            error_msg = (
                "⚠️ Превышен лимит запросов к OpenAI API.\n\n"
                "Пожалуйста, подождите несколько минут и попробуйте снова."
            )
            logger.warning(f"Превышен лимит запросов к OpenAI API: {str(e)}")
            return error_msg
        except APITimeoutError as e:
            error_msg = (
                "⏱️ Таймаут при запросе к OpenAI API.\n\n"
                "Попробуйте повторить запрос через несколько секунд."
            )
            logger.error(f"Таймаут OpenAI API: {str(e)}")
            return error_msg
        except APIConnectionError as e:
            error_msg = (
                "🔌 Ошибка подключения к OpenAI API.\n\n"
                "Проверьте интернет-соединение и попробуйте снова."
            )
            logger.error(f"Ошибка подключения к OpenAI API: {str(e)}")
            return error_msg
        except APIError as e:
            error_msg = (
                f"❌ Ошибка OpenAI API: {str(e)}\n\n"
                "Попробуйте повторить запрос позже."
            )
            logger.error(f"Ошибка OpenAI API: {str(e)}", exc_info=True)
            return error_msg
        except Exception as e:
            logger.error(f"Неожиданная ошибка при запросе к OpenAI API: {str(e)}", exc_info=True)
            return f"❌ Произошла неожиданная ошибка при обращении к OpenAI API: {str(e)}"
        
        assistant_message = response.choices[0].message
        messages.append(assistant_message)
        
        # Сохраняем ответ ассистента в историю (включая tool calls)
        if user_id:
            assistant_content = assistant_message.content or ""
            if assistant_message.tool_calls:
                # Если есть tool calls, сохраняем информацию о них
                tool_calls_info = []
                for tc in assistant_message.tool_calls:
                    tool_calls_info.append({
                        "id": tc.id,
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    })
                conversation_history.add_message(
                    user_id,
                    "assistant",
                    assistant_content,
                    metadata={"tool_calls": tool_calls_info}
                )
            else:
                conversation_history.add_message(user_id, "assistant", assistant_content)
        
        # Если модель хочет вызвать инструмент
        if assistant_message.tool_calls:
            logger.info(f"OpenAI запросил вызов инструментов: {len(assistant_message.tool_calls)}")
            for tool_call in assistant_message.tool_calls:
                function_name = tool_call.function.name
                try:
                    function_args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError as e:
                    logger.error(f"Ошибка парсинга аргументов инструмента {function_name}: {str(e)}")
                    function_args = {}
                
                logger.info(f"Вызов MCP инструмента: {function_name} с аргументами: {function_args}")
                
                # Вызываем MCP инструмент
                tool_result = mcp_client.call_tool(function_name, function_args)
                
                # Проверяем, что tool_result не None
                if tool_result is None:
                    logger.error(f"Инструмент {function_name} вернул None")
                    tool_result = {
                        "success": False,
                        "error": "Инструмент вернул пустой результат"
                    }
                
                if tool_result.get("success"):
                    logger.info(f"Инструмент {function_name} выполнен успешно")
                else:
                    logger.error(f"Ошибка выполнения инструмента {function_name}: {tool_result.get('error')}")
                
                # Форматируем результат
                if tool_result.get("success"):
                    result = tool_result.get("result")
                    message = tool_result.get("message", "")
                    
                    # Проверяем, что result не None
                    if result is None:
                        logger.warning(f"Результат инструмента {function_name} равен None")
                        result = {}
                    
                    # Форматируем результат для разных типов инструментов
                    if function_name == "list_products":
                        if isinstance(result, list) and len(result) > 0:
                            formatted_result = f"📦 Список товаров (всего: {len(result)}):\n\n"
                            # Показываем только первые 15 товаров для оптимизации
                            max_products = 15
                            for product in result[:max_products]:
                                quantity_text = f" | Кол-во: {product.get('quantity', 0)}" if product.get('quantity', 0) >= 0 else ""
                                formatted_result += f"• {product['name']} ({product['category']}) - {product['price']:.2f} руб.{quantity_text}\n"
                            
                            # Ограничиваем размер сообщения
                            if len(formatted_result) > 3500:
                                formatted_result = formatted_result[:3500] + "\n\n... (сообщение обрезано)"
                            
                            if len(result) > max_products:
                                formatted_result += f"\n... и еще {len(result) - max_products} товаров"
                            result_text = formatted_result
                        else:
                            result_text = "Товары не найдены"
                    elif function_name == "find_product":
                        if isinstance(result, list) and len(result) > 0:
                            formatted_result = f"🔍 Найдено товаров: {len(result)}\n\n"
                            max_products = 20  # Ограничиваем количество для отображения
                            for product in result[:max_products]:
                                quantity_text = f" | Кол-во: {product.get('quantity', 0)}" if product.get('quantity', 0) >= 0 else ""
                                formatted_result += f"• {product['name']} ({product['category']}) - {product['price']:.2f} руб.{quantity_text}\n"
                            
                            # Ограничиваем размер сообщения
                            if len(formatted_result) > 3500:
                                formatted_result = formatted_result[:3500] + "\n\n... (сообщение обрезано)"
                            
                            if len(result) > max_products:
                                formatted_result += f"\n... и еще {len(result) - max_products} товаров"
                            result_text = formatted_result
                        else:
                            result_text = "Товары не найдены"
                    elif function_name == "add_product":
                        product = result
                        quantity_text = f"\nКоличество: {product.get('quantity', 0)} шт." if product.get('quantity', 0) >= 0 else ""
                        result_text = f"✅ Товар успешно добавлен!\n\nНазвание: {product['name']}\nКатегория: {product['category']}\nЦена: {product['price']:.2f} руб.{quantity_text}"
                    elif function_name == "calculate":
                        result_text = f"Результат: {result}"
                    elif function_name == "get_product_by_id":
                        product = result
                        quantity_text = f"\nКоличество: {product.get('quantity', 0)} шт." if product.get('quantity', 0) >= 0 else ""
                        result_text = (
                            f"🔍 Товар найден по ID:\n\n"
                            f"ID: {product['id']}\n"
                            f"Название: {product['name']}\n"
                            f"Категория: {product['category']}\n"
                            f"Цена: {product['price']:.2f} руб.{quantity_text}"
                        )
                    elif function_name == "find_similar_products":
                        if isinstance(result, list) and len(result) > 0:
                            formatted_result = f"🔍 Найдено похожих товаров: {len(result)}\n\n"
                            max_products = 15
                            for product in result[:max_products]:
                                quantity_text = f" | Кол-во: {product.get('quantity', 0)}" if product.get('quantity', 0) >= 0 else ""
                                formatted_result += (
                                    f"• ID: {product['id']} | "
                                    f"{product['name']} ({product['category']}) - "
                                    f"{product['price']:.2f} руб.{quantity_text}\n"
                                )
                            
                            if len(formatted_result) > 3500:
                                formatted_result = formatted_result[:3500] + "\n\n... (сообщение обрезано)"
                            
                            if len(result) > max_products:
                                formatted_result += f"\n... и еще {len(result) - max_products} товаров"
                            result_text = formatted_result
                        else:
                            result_text = "Похожие товары не найдены"
                    elif function_name == "get_crypto_price":
                        # Для get_crypto_price result уже содержит success напрямую из external_apis
                        if result and isinstance(result, dict) and result.get("success"):
                            crypto_id = result.get("crypto_id", "").title()
                            currency = result.get("currency", "USD")
                            price = result.get("price", 0)
                            change_24h = result.get("change_24h")
                            market_cap = result.get("market_cap_formatted")
                            
                            result_text = f"💰 {crypto_id} ({currency})\n\n"
                            result_text += f"Цена: {price:,.2f} {currency}\n"
                            
                            if change_24h is not None:
                                change_symbol = "📈" if change_24h >= 0 else "📉"
                                result_text += f"{change_symbol} Изменение за 24ч: {change_24h:+.2f}%\n"
                            
                            if market_cap:
                                result_text += f"Рыночная капитализация: {market_cap} {currency}"
                        else:
                            error_msg = result.get('error', 'Неизвестная ошибка') if result and isinstance(result, dict) else 'Ошибка получения данных'
                            result_text = f"❌ Ошибка: {error_msg}"
                    elif function_name == "search_games":
                        # Для search_games result уже содержит success напрямую из external_apis
                        if result and isinstance(result, dict) and result.get("success"):
                            games = result.get("games", [])
                            total = result.get("total", 0)
                            query = result.get("query", "")
                            
                            if len(games) > 0:
                                result_text = f"🎮 Найдено игр по запросу '{query}': {len(games)} из {total}\n\n"
                                for game in games[:10]:  # Показываем первые 10
                                    name = game.get("name", "Неизвестно")
                                    released = game.get("released", "Неизвестно")
                                    rating = game.get("rating")
                                    metacritic = game.get("metacritic")
                                    platforms = ", ".join(game.get("platforms", [])[:3])  # Первые 3 платформы
                                    
                                    result_text += f"🎯 {name}\n"
                                    if released != "Неизвестно":
                                        result_text += f"   📅 Выпуск: {released}\n"
                                    if rating:
                                        result_text += f"   ⭐ Рейтинг: {rating:.1f}/5\n"
                                    if metacritic:
                                        result_text += f"   🎯 Metacritic: {metacritic}\n"
                                    if platforms:
                                        result_text += f"   🖥️ Платформы: {platforms}\n"
                                    result_text += "\n"
                                
                                if len(games) > 10:
                                    result_text += f"... и еще {len(games) - 10} игр"
                            else:
                                result_text = f"❌ Игры по запросу '{query}' не найдены"
                        else:
                            error_msg = result.get('error', 'Неизвестная ошибка') if result and isinstance(result, dict) else 'Ошибка получения данных'
                            result_text = f"❌ Ошибка: {error_msg}"
                    elif function_name == "translate_text":
                        # Для translate_text result уже содержит success напрямую из external_apis
                        if result and isinstance(result, dict) and result.get("success"):
                            original = result.get("original_text", "")
                            translated = result.get("translated_text", "")
                            source_lang = result.get("source_lang", "")
                            target_lang = result.get("target_lang", "")
                            
                            result_text = f"🌐 Перевод текста\n\n"
                            result_text += f"Исходный текст ({source_lang}):\n{original}\n\n"
                            result_text += f"Переведенный текст ({target_lang}):\n{translated}"
                        else:
                            error_msg = result.get('error', 'Неизвестная ошибка') if result and isinstance(result, dict) else 'Ошибка получения данных'
                            result_text = f"❌ Ошибка перевода: {error_msg}"
                    else:
                        result_text = json.dumps(result, ensure_ascii=False, indent=2)
                    
                    # Добавляем результат в сообщения
                    tool_message = {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result_text
                    }
                    messages.append(tool_message)
                    
                    # Сохраняем tool call в историю
                    if user_id:
                        conversation_history.add_message(
                            user_id, 
                            "tool", 
                            result_text,
                            metadata={"tool_call_id": tool_call.id, "name": function_name}
                        )
                else:
                    error_msg = tool_result.get("error", "Неизвестная ошибка")
                    tool_message = {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": f"Ошибка: {error_msg}"
                    }
                    messages.append(tool_message)
                    
                    # Сохраняем ошибку tool call в историю
                    if user_id:
                        conversation_history.add_message(
                            user_id,
                            "tool",
                            f"Ошибка: {error_msg}",
                            metadata={"tool_call_id": tool_call.id, "name": function_name}
                        )
            
            # Второй запрос к OpenAI с результатами инструментов
            logger.debug("Отправка второго запроса к OpenAI API с результатами инструментов")
            try:
                # Ограничиваем размер истории для второго запроса
                if len(messages) > 15:  # system + последние 14 сообщений
                    messages = [messages[0]] + messages[-14:]
                    logger.debug(f"История для второго запроса ограничена до {len(messages)} сообщений")
                
                final_response = openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=messages,
                    temperature=0.7,
                    max_tokens=800  # Ограничиваем размер финального ответа
                )
                logger.debug("Получен финальный ответ от OpenAI API")
                assistant_response = final_response.choices[0].message.content
                
                # Сохраняем ответ ассистента в историю
                if user_id:
                    conversation_history.add_message(user_id, "assistant", assistant_response)
                
                return assistant_response
            except PermissionDeniedError as e:
                error_body = getattr(e, 'body', {}) or {}
                error_code = error_body.get('error', {}).get('code', '') if isinstance(error_body, dict) else ''
                if error_code == 'unsupported_country_region_territory':
                    # Возвращаем результат инструмента напрямую, если OpenAI недоступен
                    logger.warning("OpenAI недоступен, возвращаем результат инструмента напрямую")
                    result_text = "Результат получен, но OpenAI API недоступен для финальной обработки."
                    if messages and messages[-1].get("role") == "tool":
                        result_text = messages[-1].get("content", result_text)
                    
                    # Сохраняем финальный ответ в историю
                    if user_id:
                        conversation_history.add_message(user_id, "assistant", result_text)
                    
                    return result_text
                raise
            except (APIError, APIConnectionError, APITimeoutError, RateLimitError) as e:
                logger.error(f"Ошибка при втором запросе к OpenAI API: {str(e)}", exc_info=True)
                # Возвращаем результат инструмента напрямую
                result_text = "Результат получен, но произошла ошибка при финальной обработке."
                if messages and messages[-1].get("role") == "tool":
                    result_text = messages[-1].get("content", result_text)
                
                # Сохраняем финальный ответ в историю
                if user_id:
                    conversation_history.add_message(user_id, "assistant", result_text)
                
                return result_text
            except Exception as e:
                logger.error(f"Неожиданная ошибка при втором запросе к OpenAI API: {str(e)}", exc_info=True)
                # Возвращаем результат инструмента напрямую
                result_text = "Результат получен, но произошла ошибка при финальной обработке."
                if messages and messages[-1].get("role") == "tool":
                    result_text = messages[-1].get("content", result_text)
                
                # Сохраняем финальный ответ в историю
                if user_id:
                    conversation_history.add_message(user_id, "assistant", result_text)
                
                return result_text
        else:
            # Модель ответила без использования инструментов
            logger.debug("OpenAI ответил без использования инструментов")
            assistant_response = assistant_message.content
            
            # Сохраняем ответ ассистента в историю
            if user_id:
                conversation_history.add_message(user_id, "assistant", assistant_response)
            
            return assistant_response
    
    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения пользователя: {str(e)}", exc_info=True)
        return f"Произошла ошибка при обработке запроса: {str(e)}"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    logger.info(f"Команда /start от пользователя (ID: {user.id}, username: {user.username})")
    
    # Очищаем историю при старте (опционально, можно закомментировать)
    # conversation_history.clear_history(user.id)
    
    welcome_message = """👋 Привет! Я бот для работы с базой данных товаров и внешними API.

Я могу помочь вам:
📦 Работа с товарами:
• Показать список всех товаров
• Найти товар по названию или ID
• Найти похожие товары
• Добавить новый товар

💰 Криптовалюты:
• Узнать цену Bitcoin, Ethereum и других криптовалют

🎮 Игры:
• Найти информацию об играх через RAWG API

🌐 Переводы:
• Перевести текст на разные языки

🔢 Вычисления:
• Выполнить математические вычисления

Просто напишите мне, что вы хотите сделать, например:
• "покажи все товары"
• "найди чай"
• "цена биткоина"
• "найди игру Minecraft"
• "переведи Hello на русский"
• "посчитай 25 * 4 + 10"

Также доступны прямые команды:
• /products - список всех товаров
• /find <название> - поиск товара
• /product_id <id> - найти товар по ID
• /similar <название> [категория] - найти похожие товары
• /clear - очистить историю диалога

💡 Я помню наш разговор! Можете задавать уточняющие вопросы.

Начнем! 🚀"""
    
    await update.message.reply_text(welcome_message)


async def products_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /products - список всех товаров"""
    user = update.effective_user
    logger.info(f"Команда /products от пользователя (ID: {user.id}, username: {user.username})")
    
    try:
        tool_result = mcp_client.call_tool("list_products", {})
        
        if tool_result.get("success"):
            products = tool_result.get("result", [])
            if isinstance(products, list) and len(products) > 0:
                response = "📦 Список товаров:\n\n"
                for product in products[:20]:  # Показываем первые 20
                    quantity_text = f" | Кол-во: {product.get('quantity', 0)}" if product.get('quantity', 0) >= 0 else ""
                    response += f"• {product['name']} ({product['category']}) - {product['price']:.2f} руб.{quantity_text}\n"
                if len(products) > 20:
                    response += f"\n... и еще {len(products) - 20} товаров"
            else:
                response = "Товары не найдены"
        else:
            response = f"❌ Ошибка: {tool_result.get('error', 'Неизвестная ошибка')}"
        
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /products: {str(e)}", exc_info=True)
        await update.message.reply_text(f"❌ Произошла ошибка: {str(e)}")


async def find_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /find - поиск товара"""
    user = update.effective_user
    search_query = " ".join(context.args) if context.args else ""
    
    logger.info(f"Команда /find от пользователя (ID: {user.id}, username: {user.username}): {search_query}")
    
    if not search_query:
        await update.message.reply_text("❌ Укажите название товара для поиска.\nПример: /find чай")
        return
    
    try:
        tool_result = mcp_client.call_tool("find_product", {"name": search_query})
        
        if tool_result.get("success"):
            products = tool_result.get("result", [])
            if isinstance(products, list) and len(products) > 0:
                response = f"🔍 Найдено товаров: {len(products)}\n\n"
                for product in products:
                    quantity_text = f" | Кол-во: {product.get('quantity', 0)}" if product.get('quantity', 0) >= 0 else ""
                    response += f"• {product['name']} ({product['category']}) - {product['price']:.2f} руб.{quantity_text}\n"
            else:
                response = f"❌ Товары с названием '{search_query}' не найдены"
        else:
            response = f"❌ Ошибка: {tool_result.get('error', 'Неизвестная ошибка')}"
        
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /find: {str(e)}", exc_info=True)
        await update.message.reply_text(f"❌ Произошла ошибка: {str(e)}")


async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /clear - очистка истории диалога"""
    user = update.effective_user
    logger.info(f"Команда /clear от пользователя (ID: {user.id}, username: {user.username})")
    
    try:
        conversation_history.clear_history(user.id)
        await update.message.reply_text(
            "✅ История диалога очищена!\n\n"
            "Теперь я не помню предыдущие сообщения. Начнем новый диалог! 🆕"
        )
    except Exception as e:
        logger.error(f"Ошибка при очистке истории: {str(e)}", exc_info=True)
        await update.message.reply_text(f"❌ Произошла ошибка при очистке истории: {str(e)}")


async def product_id_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /product_id - поиск товара по ID"""
    user = update.effective_user
    product_id_str = " ".join(context.args) if context.args else ""
    
    logger.info(f"Команда /product_id от пользователя (ID: {user.id}, username: {user.username}): {product_id_str}")
    
    if not product_id_str:
        await update.message.reply_text("❌ Укажите ID товара для поиска.\nПример: /product_id 1")
        return
    
    try:
        product_id = int(product_id_str)
    except ValueError:
        await update.message.reply_text("❌ ID товара должен быть числом.\nПример: /product_id 1")
        return
    
    try:
        tool_result = mcp_client.call_tool("get_product_by_id", {"product_id": product_id})
        
        if tool_result.get("success"):
            product = tool_result.get("result")
            quantity_text = f"\nКоличество: {product.get('quantity', 0)} шт." if product.get('quantity', 0) >= 0 else ""
            response = (
                f"🔍 Товар найден:\n\n"
                f"ID: {product['id']}\n"
                f"Название: {product['name']}\n"
                f"Категория: {product['category']}\n"
                f"Цена: {product['price']:.2f} руб.{quantity_text}"
            )
        else:
            response = f"❌ {tool_result.get('error', 'Товар не найден')}"
        
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /product_id: {str(e)}", exc_info=True)
        await update.message.reply_text(f"❌ Произошла ошибка: {str(e)}")


async def similar_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /similar - поиск похожих товаров"""
    user = update.effective_user
    args = context.args if context.args else []
    
    logger.info(f"Команда /similar от пользователя (ID: {user.id}, username: {user.username}): {args}")
    
    if not args:
        await update.message.reply_text(
            "❌ Укажите название товара для поиска похожих.\n"
            "Пример: /similar чай\n"
            "Или с категорией: /similar чай Электроника"
        )
        return
    
    name = args[0]
    category = args[1] if len(args) > 1 else None
    limit = 10
    
    try:
        tool_result = mcp_client.call_tool("find_similar_products", {
            "name": name,
            "category": category,
            "limit": limit
        })
        
        if tool_result.get("success"):
            products = tool_result.get("result", [])
            if isinstance(products, list) and len(products) > 0:
                response = f"🔍 Найдено похожих товаров: {len(products)}\n\n"
                for product in products:
                    quantity_text = f" | Кол-во: {product.get('quantity', 0)}" if product.get('quantity', 0) >= 0 else ""
                    response += (
                        f"• ID: {product['id']} | "
                        f"{product['name']} ({product['category']}) - "
                        f"{product['price']:.2f} руб.{quantity_text}\n"
                    )
            else:
                response = f"❌ Похожие товары на '{name}' не найдены"
        else:
            response = f"❌ Ошибка: {tool_result.get('error', 'Неизвестная ошибка')}"
        
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /similar: {str(e)}", exc_info=True)
        await update.message.reply_text(f"❌ Произошла ошибка: {str(e)}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик текстовых сообщений"""
    user = update.effective_user
    user_message = update.message.text
    
    logger.info(f"Сообщение от пользователя (ID: {user.id}, username: {user.username}): {user_message}")
    
    # Показываем индикатор печати
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    
    # Обрабатываем сообщение
    response = await process_user_message(
        user_message, 
        user_id=user.id, 
        username=user.username
    )
    
    logger.debug(f"Ответ пользователю (ID: {user.id}): {response[:100]}")
    
    # Отправляем ответ с обработкой таймаутов
    try:
        await update.message.reply_text(response)
    except TimedOut:
        logger.warning(f"Таймаут при отправке сообщения пользователю (ID: {user.id})")
        try:
            # Пытаемся отправить короткое сообщение об ошибке
            await update.message.reply_text(
                "⏱️ Произошел таймаут при отправке ответа. Попробуйте повторить запрос."
            )
        except Exception as e:
            logger.error(f"Не удалось отправить сообщение об ошибке таймаута: {str(e)}")
    except NetworkError as e:
        logger.error(f"Ошибка сети при отправке сообщения: {str(e)}")
        try:
            await update.message.reply_text(
                "🔌 Произошла ошибка сети. Попробуйте повторить запрос позже."
            )
        except Exception:
            pass
    except Exception as e:
        logger.error(f"Ошибка при отправке сообщения пользователю: {str(e)}", exc_info=True)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик ошибок"""
    error = context.error
    logger.error(f"Ошибка в обработчике Telegram: {str(error)}", exc_info=error)
    
    if update and update.message:
        user = update.effective_user
        logger.info(f"Отправка сообщения об ошибке пользователю (ID: {user.id})")
        
        # Определяем тип ошибки и сообщение
        if isinstance(error, TimedOut):
            error_message = "⏱️ Произошел таймаут при обработке запроса. Попробуйте повторить."
        elif isinstance(error, NetworkError):
            error_message = "🔌 Произошла ошибка сети. Проверьте соединение и попробуйте снова."
        else:
            error_message = "Произошла ошибка при обработке вашего запроса. Попробуйте еще раз."
        
        try:
            await update.message.reply_text(error_message)
        except TimedOut:
            logger.error("Таймаут при отправке сообщения об ошибке")
        except Exception as e:
            logger.error(f"Ошибка при отправке сообщения об ошибке: {str(e)}", exc_info=True)


def main():
    """Основная функция запуска бота"""
    logger.info("=" * 60)
    logger.info("Запуск Telegram бота")
    
    # Проверяем доступность MCP сервера
    logger.info("Проверка доступности MCP сервера...")
    if not mcp_client.health_check():
        logger.warning("⚠️  MCP сервер недоступен!")
        logger.warning("   Убедитесь, что сервер запущен на http://localhost:8000")
        logger.warning("   Бот будет работать, но инструменты могут быть недоступны.")
    else:
        logger.info("✅ MCP сервер доступен")
    
    # Получаем список инструментов
    tools = get_available_tools()
    logger.info(f"✅ Загружено инструментов: {len(tools)}")
    for tool in tools:
        logger.info(f"   - {tool['name']}")
    
    # Создаем приложение бота
    logger.info("Инициализация Telegram бота...")
    try:
        application = Application.builder().token(TELEGRAM_API_TOKEN).build()
    except Exception as e:
        logger.critical(f"Ошибка при создании приложения бота: {str(e)}", exc_info=True)
        raise
    
    # Регистрируем обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("products", products_command))
    application.add_handler(CommandHandler("find", find_command))
    application.add_handler(CommandHandler("product_id", product_id_command))
    application.add_handler(CommandHandler("similar", similar_command))
    application.add_handler(CommandHandler("clear", clear_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_error_handler(error_handler)
    
    # Запускаем бота с повторными попытками при ошибках подключения
    logger.info("🤖 Запуск Telegram бота...")
    logger.info("=" * 60)
    
    max_retries = 3
    retry_delay = 5  # секунд
    
    try:
        for attempt in range(1, max_retries + 1):
            try:
                logger.info(f"Попытка {attempt}/{max_retries} запуска бота...")
                # Запуск с обработкой ошибок подключения
                application.run_polling(
                    allowed_updates=Update.ALL_TYPES,
                    drop_pending_updates=True,  # Игнорировать обновления, полученные до запуска
                    close_loop=False
                )
                # Если дошли сюда, значит бот успешно запущен и работает
                break
            except KeyboardInterrupt:
                logger.info("Получен сигнал остановки бота")
                break
            except TimedOut as e:
                logger.error(f"Таймаут при подключении к Telegram API (попытка {attempt}/{max_retries}): {str(e)}")
                if attempt < max_retries:
                    logger.info(f"Повторная попытка через {retry_delay} секунд...")
                    logger.info("Возможные причины:")
                    logger.info("  - Проблемы с интернет-соединением")
                    logger.info("  - Telegram API временно недоступен")
                    logger.info("  - Проблемы с прокси или файрволом")
                    time.sleep(retry_delay)
                    continue
                else:
                    logger.critical("Не удалось подключиться к Telegram API после всех попыток")
                    logger.critical("Проверьте:")
                    logger.critical("  - Интернет-соединение")
                    logger.critical("  - Правильность TELEGRAM_API_TOKEN")
                    logger.critical("  - Доступность Telegram API")
                    raise
            except NetworkError as e:
                logger.error(f"Ошибка сети при подключении к Telegram API (попытка {attempt}/{max_retries}): {str(e)}")
                if attempt < max_retries:
                    logger.info(f"Повторная попытка через {retry_delay} секунд...")
                    time.sleep(retry_delay)
                    continue
                else:
                    logger.critical("Не удалось подключиться к Telegram API из-за проблем с сетью")
                    logger.critical("Проверьте интернет-соединение и попробуйте снова.")
                    raise
            except Exception as e:
                error_type = type(e).__name__
                if error_type == "TimedOut" or error_type == "NetworkError":
                    # Эти ошибки уже обработаны выше, но на всякий случай
                    if attempt < max_retries:
                        logger.warning(f"Ошибка подключения (попытка {attempt}/{max_retries}): {str(e)}")
                        time.sleep(retry_delay)
                        continue
                logger.critical(f"Критическая ошибка при работе бота: {str(e)}", exc_info=True)
                raise
    finally:
        logger.info("Telegram бот остановлен")


if __name__ == "__main__":
    main()

