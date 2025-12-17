import ast
import operator
from typing import Any, Dict, List
import logging
from db import Database
from external_apis import get_crypto_price, search_games, translate_text

# Настройка логирования
logger = logging.getLogger("mcp_server.tools")

db = Database()

# Безопасные операции для калькулятора
SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_eval(expression: str) -> float:
    """
    Безопасный калькулятор без использования eval.
    Использует AST для парсинга и вычисления математических выражений.
    Разрешает только числовые операции и константы.
    """
    try:
        # Парсим выражение в AST
        tree = ast.parse(expression, mode='eval')
        
        def eval_node(node):
            # Поддержка Python 3.8+ и более старых версий
            if hasattr(ast, 'Constant') and isinstance(node, ast.Constant):
                value = node.value
                if not isinstance(value, (int, float)):
                    raise ValueError("Поддерживаются только числовые значения")
                return value
            elif hasattr(ast, 'Num') and isinstance(node, ast.Num):
                return node.n
            
            elif isinstance(node, ast.BinOp):
                left = eval_node(node.left)
                right = eval_node(node.right)
                op = SAFE_OPERATORS.get(type(node.op))
                if op is None:
                    raise ValueError(f"Неподдерживаемая операция: {type(node.op).__name__}")
                try:
                    return op(left, right)
                except ZeroDivisionError:
                    raise ValueError("Деление на ноль")
                except Exception as e:
                    raise ValueError(f"Ошибка при выполнении операции: {str(e)}")
            
            elif isinstance(node, ast.UnaryOp):
                operand = eval_node(node.operand)
                op = SAFE_OPERATORS.get(type(node.op))
                if op is None:
                    raise ValueError(f"Неподдерживаемая операция: {type(node.op).__name__}")
                return op(operand)
            
            else:
                raise ValueError(f"Неподдерживаемый элемент: {type(node).__name__}. Разрешены только числа и математические операции.")
        
        result = eval_node(tree.body)
        
        if not isinstance(result, (int, float)):
            raise ValueError("Результат должен быть числом")
        
        return float(result)
    
    except ValueError:
        raise
    except SyntaxError as e:
        raise ValueError(f"Синтаксическая ошибка в выражении: {str(e)}")
    except Exception as e:
        raise ValueError(f"Ошибка вычисления выражения: {str(e)}")


# MCP инструменты
MCP_TOOLS = [
    {
        "name": "list_products",
        "description": "Получить список всех товаров из базы данных",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "find_product",
        "description": "Найти товары по совпадению имени (поиск по частичному совпадению)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Название товара для поиска (частичное совпадение)"
                }
            },
            "required": ["name"]
        }
    },
    {
        "name": "add_product",
        "description": "Добавить новый товар в базу данных",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Название товара"
                },
                "category": {
                    "type": "string",
                    "description": "Категория товара"
                },
                "price": {
                    "type": "number",
                    "description": "Цена товара"
                },
                "quantity": {
                    "type": "integer",
                    "description": "Количество товара на складе (по умолчанию 0)"
                }
            },
            "required": ["name", "category", "price"]
        }
    },
    {
        "name": "calculate",
        "description": "Безопасный калькулятор для вычисления математических выражений (поддерживает +, -, *, /, **, %, //)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Математическое выражение для вычисления (например: '2 + 2', '10 * 5', '100 / 4')"
                }
            },
            "required": ["expression"]
        }
    },
    {
        "name": "get_product_by_id",
        "description": "Получить товар по его ID (уникальному идентификатору)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "integer",
                    "description": "ID товара для поиска"
                }
            },
            "required": ["product_id"]
        }
    },
    {
        "name": "find_similar_products",
        "description": "Найти похожие товары по названию и категории. Возвращает товары с похожими названиями, отсортированные по релевантности",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Название товара для поиска похожих"
                },
                "category": {
                    "type": "string",
                    "description": "Категория для фильтрации результатов (опционально)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Максимальное количество результатов (по умолчанию 10)"
                }
            },
            "required": ["name"]
        }
    },
    {
        "name": "get_crypto_price",
        "description": "Получить текущую стоимость криптовалюты (Bitcoin, Ethereum, Dogecoin и др.) через CoinGecko API. Бесплатный API без ключа.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "crypto_id": {
                    "type": "string",
                    "description": "ID криптовалюты (например: 'bitcoin', 'ethereum', 'dogecoin', 'binancecoin', 'cardano', 'solana')"
                },
                "vs_currency": {
                    "type": "string",
                    "description": "Валюта для сравнения (по умолчанию 'usd', можно: 'eur', 'rub', 'btc')"
                }
            },
            "required": ["crypto_id"]
        }
    },
    {
        "name": "search_games",
        "description": "Поиск игр через RAWG API (база данных игр). Бесплатный API, можно использовать без ключа, но с ограничениями.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Поисковый запрос (название игры)"
                },
                "page_size": {
                    "type": "integer",
                    "description": "Количество результатов (по умолчанию 10, максимум 20)"
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "translate_text",
        "description": "Перевести текст через LibreTranslate API (бесплатный публичный API). Поддерживает множество языков.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Текст для перевода"
                },
                "source_lang": {
                    "type": "string",
                    "description": "Исходный язык (по умолчанию 'auto' - автоопределение, можно: 'en', 'ru', 'es', 'fr', 'de', 'it', 'pt', 'zh', 'ja', 'ko', 'ar')"
                },
                "target_lang": {
                    "type": "string",
                    "description": "Целевой язык (по умолчанию 'ru' - русский, можно: 'en', 'es', 'fr', 'de', 'it', 'pt', 'zh', 'ja', 'ko', 'ar')"
                }
            },
            "required": ["text"]
        }
    }
]


def execute_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Выполнить MCP инструмент"""
    logger.debug(f"Начало выполнения инструмента: {tool_name}")
    try:
        if tool_name == "list_products":
            logger.info("Выполнение list_products")
            products = db.list_products()
            logger.info(f"Получено товаров из БД: {len(products)}")
            return {
                "success": True,
                "result": products,
                "message": f"Найдено товаров: {len(products)}"
            }
        
        elif tool_name == "find_product":
            name = arguments.get("name", "")
            logger.info(f"Поиск товара по имени: '{name}'")
            if not name:
                logger.warning("Параметр 'name' не передан для find_product")
                return {
                    "success": False,
                    "error": "Параметр 'name' обязателен"
                }
            products = db.find_product(name)
            logger.info(f"Найдено товаров: {len(products)}")
            return {
                "success": True,
                "result": products,
                "message": f"Найдено товаров: {len(products)}"
            }
        
        elif tool_name == "add_product":
            name = arguments.get("name", "")
            category = arguments.get("category", "")
            price = arguments.get("price")
            quantity = arguments.get("quantity", 0)
            
            logger.info(f"Добавление товара: name={name}, category={category}, price={price}, quantity={quantity}")
            
            if not name or not category or price is None:
                logger.warning(f"Неполные данные для add_product: name={name}, category={category}, price={price}")
                return {
                    "success": False,
                    "error": "Все параметры (name, category, price) обязательны"
                }
            
            try:
                price = float(price)
            except (ValueError, TypeError) as e:
                logger.error(f"Ошибка преобразования цены в число: {price}, ошибка: {str(e)}")
                return {
                    "success": False,
                    "error": "Параметр 'price' должен быть числом"
                }
            
            try:
                quantity = int(quantity) if quantity is not None else 0
                if quantity < 0:
                    quantity = 0
            except (ValueError, TypeError):
                logger.warning(f"Некорректное значение quantity: {quantity}, используется 0")
                quantity = 0
            
            product = db.add_product(name, category, price, quantity)
            logger.info(f"Товар успешно добавлен с ID: {product['id']}")
            return {
                "success": True,
                "result": product,
                "message": f"Товар '{name}' успешно добавлен"
            }
        
        elif tool_name == "calculate":
            expression = arguments.get("expression", "")
            logger.info(f"Вычисление выражения: {expression}")
            if not expression:
                logger.warning("Параметр 'expression' не передан для calculate")
                return {
                    "success": False,
                    "error": "Параметр 'expression' обязателен"
                }
            
            try:
                result = safe_eval(expression)
                logger.info(f"Результат вычисления {expression} = {result}")
                return {
                    "success": True,
                    "result": result,
                    "message": f"Результат вычисления: {result}"
                }
            except ValueError as e:
                logger.error(f"Ошибка вычисления выражения '{expression}': {str(e)}")
                return {
                    "success": False,
                    "error": str(e)
                }
        
        elif tool_name == "get_product_by_id":
            product_id = arguments.get("product_id")
            logger.info(f"Поиск товара по ID: {product_id}")
            
            if product_id is None:
                logger.warning("Параметр 'product_id' не передан для get_product_by_id")
                return {
                    "success": False,
                    "error": "Параметр 'product_id' обязателен"
                }
            
            try:
                product_id = int(product_id)
            except (ValueError, TypeError):
                logger.error(f"Ошибка преобразования product_id в число: {product_id}")
                return {
                    "success": False,
                    "error": "Параметр 'product_id' должен быть числом"
                }
            
            product = db.get_product_by_id(product_id)
            
            if product:
                logger.info(f"Товар найден: ID={product_id}, name={product['name']}")
                return {
                    "success": True,
                    "result": product,
                    "message": f"Товар найден: {product['name']}"
                }
            else:
                logger.info(f"Товар с ID {product_id} не найден")
                return {
                    "success": False,
                    "error": f"Товар с ID {product_id} не найден"
                }
        
        elif tool_name == "find_similar_products":
            name = arguments.get("name", "")
            category = arguments.get("category")
            limit = arguments.get("limit", 10)
            
            logger.info(f"Поиск похожих товаров: name={name}, category={category}, limit={limit}")
            
            if not name:
                logger.warning("Параметр 'name' не передан для find_similar_products")
                return {
                    "success": False,
                    "error": "Параметр 'name' обязателен"
                }
            
            try:
                if limit is not None:
                    limit = int(limit)
                    if limit < 1:
                        limit = 10
            except (ValueError, TypeError):
                logger.warning(f"Некорректное значение limit: {limit}, используется значение по умолчанию 10")
                limit = 10
            
            products = db.find_similar_products(name, category, limit)
            logger.info(f"Найдено похожих товаров: {len(products)}")
            
            return {
                "success": True,
                "result": products,
                "message": f"Найдено похожих товаров: {len(products)}"
            }
        
        elif tool_name == "get_crypto_price":
            crypto_id = arguments.get("crypto_id", "")
            vs_currency = arguments.get("vs_currency", "usd")
            
            logger.info(f"Запрос цены криптовалюты: {crypto_id} в {vs_currency}")
            
            if not crypto_id:
                logger.warning("Параметр 'crypto_id' не передан для get_crypto_price")
                return {
                    "success": False,
                    "error": "Параметр 'crypto_id' обязателен"
                }
            
            api_result = get_crypto_price(crypto_id, vs_currency)
            # external_apis возвращает структуру с success и данными напрямую
            # Нужно обернуть в стандартный формат MCP
            if api_result.get("success"):
                return {
                    "success": True,
                    "result": api_result,  # Возвращаем весь результат как result
                    "message": f"Цена {crypto_id}: {api_result.get('price', 0)} {api_result.get('currency', 'USD')}"
                }
            else:
                return api_result  # Возвращаем ошибку как есть
        
        elif tool_name == "search_games":
            query = arguments.get("query", "")
            page_size = arguments.get("page_size", 10)
            
            logger.info(f"Поиск игр: {query}")
            
            if not query:
                logger.warning("Параметр 'query' не передан для search_games")
                return {
                    "success": False,
                    "error": "Параметр 'query' обязателен"
                }
            
            try:
                page_size = int(page_size) if page_size else 10
                page_size = min(max(page_size, 1), 20)  # От 1 до 20
            except (ValueError, TypeError):
                logger.warning(f"Некорректное значение page_size: {page_size}, используется 10")
                page_size = 10
            
            api_result = search_games(query, api_key=None, page_size=page_size)
            # external_apis возвращает структуру с success и данными напрямую
            # Нужно обернуть в стандартный формат MCP
            if api_result.get("success"):
                return {
                    "success": True,
                    "result": api_result,  # Возвращаем весь результат как result
                    "message": f"Найдено игр: {api_result.get('count', 0)}"
                }
            else:
                return api_result  # Возвращаем ошибку как есть
        
        elif tool_name == "translate_text":
            text = arguments.get("text", "")
            source_lang = arguments.get("source_lang", "auto")
            target_lang = arguments.get("target_lang", "ru")
            
            logger.info(f"Перевод текста: {text[:50]}... ({source_lang} -> {target_lang})")
            
            if not text:
                logger.warning("Параметр 'text' не передан для translate_text")
                return {
                    "success": False,
                    "error": "Параметр 'text' обязателен"
                }
            
            api_result = translate_text(text, source_lang, target_lang)
            # external_apis возвращает структуру с success и данными напрямую
            # Нужно обернуть в стандартный формат MCP
            if api_result.get("success"):
                return {
                    "success": True,
                    "result": api_result,  # Возвращаем весь результат как result
                    "message": f"Переведено: {text[:50]}... -> {api_result.get('translated_text', '')[:50]}..."
                }
            else:
                return api_result  # Возвращаем ошибку как есть
        
        else:
            logger.error(f"Попытка вызвать неизвестный инструмент: {tool_name}")
            return {
                "success": False,
                "error": f"Неизвестный инструмент: {tool_name}"
            }
    
    except Exception as e:
        logger.error(f"Неожиданная ошибка при выполнении инструмента {tool_name}: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }

