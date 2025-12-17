"""
Модуль для работы с открытыми внешними API
"""
import requests
import logging
from typing import Dict, Any, Optional, List
from config import RAWG_API_KEY

logger = logging.getLogger("mcp_server.external_apis")

# Таймауты для запросов
REQUEST_TIMEOUT = 10


def get_crypto_price(crypto_id: str, vs_currency: str = "usd") -> Dict[str, Any]:
    """
    Получить текущую стоимость криптовалюты через CoinGecko API (бесплатный, без API ключа)
    
    Args:
        crypto_id: ID криптовалюты (например: 'bitcoin', 'ethereum', 'dogecoin')
        vs_currency: Валюта для сравнения (по умолчанию 'usd')
    
    Returns:
        Словарь с информацией о цене криптовалюты
    """
    try:
        logger.info(f"Запрос цены криптовалюты: {crypto_id} в {vs_currency}")
        
        # CoinGecko API - бесплатный, без API ключа
        url = f"https://api.coingecko.com/api/v3/simple/price"
        params = {
            "ids": crypto_id.lower(),
            "vs_currencies": vs_currency.lower(),
            "include_24hr_change": "true",
            "include_market_cap": "true"
        }
        
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        
        if crypto_id.lower() not in data:
            return {
                "success": False,
                "error": f"Криптовалюта '{crypto_id}' не найдена. Попробуйте: bitcoin, ethereum, dogecoin, etc."
            }
        
        crypto_data = data[crypto_id.lower()]
        price = crypto_data.get(vs_currency.lower(), 0)
        change_24h = crypto_data.get(f"{vs_currency.lower()}_24h_change", 0)
        market_cap = crypto_data.get(f"{vs_currency.lower()}_market_cap", 0)
        
        result = {
            "success": True,
            "crypto_id": crypto_id,
            "currency": vs_currency.upper(),
            "price": price,
            "price_formatted": f"{price:,.2f}",
            "change_24h": round(change_24h, 2) if change_24h else None,
            "market_cap": market_cap,
            "market_cap_formatted": f"{market_cap:,.0f}" if market_cap else None
        }
        
        logger.info(f"Цена {crypto_id}: {price} {vs_currency.upper()}")
        return result
        
    except requests.exceptions.Timeout:
        logger.error(f"Таймаут при запросе цены криптовалюты {crypto_id}")
        return {
            "success": False,
            "error": "Таймаут при запросе к API криптовалют"
        }
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка при запросе цены криптовалюты: {str(e)}")
        return {
            "success": False,
            "error": f"Ошибка подключения к API криптовалют: {str(e)}"
        }
    except Exception as e:
        logger.error(f"Неожиданная ошибка при получении цены криптовалюты: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Ошибка при получении цены криптовалюты: {str(e)}"
        }


def search_games(query: str, api_key: Optional[str] = None, page_size: int = 10) -> Dict[str, Any]:
    """
    Поиск игр через RAWG API (бесплатный API ключ можно получить на rawg.io)
    
    Args:
        query: Поисковый запрос (название игры)
        api_key: API ключ RAWG (опционально, если не указан, используется из конфига)
        page_size: Количество результатов (по умолчанию 10)
    
    Returns:
        Словарь с результатами поиска игр
    """
    try:
        logger.info(f"Поиск игр: {query}")
        
        # RAWG API - бесплатный, но лучше использовать API ключ
        url = "https://api.rawg.io/api/games"
        params = {
            "search": query,
            "page_size": min(page_size, 20),  # Максимум 20 результатов
            "ordering": "-rating"  # Сортировка по рейтингу
        }
        
        # Используем ключ из параметра, если передан, иначе из конфига
        final_api_key = api_key if api_key else RAWG_API_KEY
        
        # Добавляем API ключ, если он есть
        if final_api_key:
            params["key"] = final_api_key
            logger.debug("Используется RAWG API ключ из конфигурации")
        else:
            logger.warning("RAWG API ключ не указан. Функция может не работать без ключа.")
        
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        
        games = []
        for game in data.get("results", []):
            games.append({
                "id": game.get("id"),
                "name": game.get("name"),
                "released": game.get("released"),
                "rating": game.get("rating"),
                "rating_top": game.get("rating_top"),
                "metacritic": game.get("metacritic"),
                "platforms": [p.get("platform", {}).get("name") for p in game.get("platforms", [])],
                "genres": [g.get("name") for g in game.get("genres", [])],
                "background_image": game.get("background_image")
            })
        
        result = {
            "success": True,
            "query": query,
            "count": len(games),
            "total": data.get("count", 0),
            "games": games
        }
        
        logger.info(f"Найдено игр: {len(games)}")
        return result
        
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 401:
            logger.error(f"RAWG API требует API ключ: {str(e)}")
            return {
                "success": False,
                "error": "RAWG API требует бесплатный API ключ. Получите ключ на https://rawg.io/apidocs"
            }
        else:
            logger.error(f"HTTP ошибка при поиске игр: {e.response.status_code} - {e.response.text}")
            return {
                "success": False,
                "error": f"Ошибка RAWG API: {e.response.status_code}"
            }
    except requests.exceptions.Timeout:
        logger.error(f"Таймаут при поиске игр: {query}")
        return {
            "success": False,
            "error": "Таймаут при запросе к RAWG API"
        }
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка при поиске игр: {str(e)}")
        return {
            "success": False,
            "error": f"Ошибка подключения к RAWG API: {str(e)}"
        }
    except Exception as e:
        logger.error(f"Неожиданная ошибка при поиске игр: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Ошибка при поиске игр: {str(e)}"
        }


def translate_text(text: str, source_lang: str = "auto", target_lang: str = "ru") -> Dict[str, Any]:
    """
    Перевести текст через LibreTranslate API (бесплатный публичный API)
    
    Args:
        text: Текст для перевода
        source_lang: Исходный язык (по умолчанию 'auto' - автоопределение)
        target_lang: Целевой язык (по умолчанию 'ru' - русский)
    
    Returns:
        Словарь с переведенным текстом
    """
    try:
        logger.info(f"Перевод текста: {text[:50]}... ({source_lang} -> {target_lang})")
        
        # Проверяем, что текст не пустой
        if not text or not text.strip():
            return {
                "success": False,
                "error": "Текст для перевода не может быть пустым"
            }
        
        # Пробуем использовать MyMemory API как основной (более стабильный, бесплатный)
        # Если не получится, пробуем LibreTranslate
        
        # Маппинг языков для MyMemory API
        lang_map = {
            "en": "en", "ru": "ru", "es": "es", "fr": "fr", "de": "de",
            "it": "it", "pt": "pt", "zh": "zh", "ja": "ja", "ko": "ko", "ar": "ar"
        }
        
        # Если source_lang = "auto", пробуем определить через простую эвристику или используем "en"
        actual_source = source_lang
        if source_lang == "auto":
            # Простая эвристика: если текст содержит кириллицу, вероятно русский
            if any('\u0400' <= char <= '\u04FF' for char in text):
                actual_source = "ru"
            else:
                actual_source = "en"  # По умолчанию английский
        
        target_mapped = lang_map.get(target_lang, target_lang)
        source_mapped = lang_map.get(actual_source, actual_source) if actual_source != "auto" else "en"
        
        # Пробуем MyMemory API (более стабильный)
        try:
            mymemory_url = "https://api.mymemory.translated.net/get"
            params = {
                "q": text,
                "langpair": f"{source_mapped}|{target_mapped}"
            }
            
            logger.debug(f"Попытка перевода через MyMemory API: {source_mapped} -> {target_mapped}")
            response = requests.get(mymemory_url, params=params, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            data = response.json()
            
            if data.get("responseStatus") == 200:
                translated_text = data.get("responseData", {}).get("translatedText", "")
                if translated_text and translated_text != text:
                    result = {
                        "success": True,
                        "original_text": text,
                        "translated_text": translated_text,
                        "source_lang": source_mapped,
                        "target_lang": target_mapped
                    }
                    logger.info(f"Перевод выполнен успешно через MyMemory API")
                    return result
        except Exception as e:
            logger.debug(f"MyMemory API недоступен: {str(e)}")
        
        # Если MyMemory не сработал, пробуем LibreTranslate
        # LibreTranslate публичный API
        urls = [
            "https://libretranslate.de/translate",
            "https://libretranslate.com/translate"
        ]
        
        payload = {
            "q": text,
            "source": source_mapped if source_mapped != "auto" else "",
            "target": target_mapped,
            "format": "text"
        }
        
        headers = {
            "Content-Type": "application/json"
        }
        
        last_error = None
        for url in urls:
            try:
                logger.debug(f"Попытка перевода через LibreTranslate {url}")
                response = requests.post(url, json=payload, headers=headers, timeout=REQUEST_TIMEOUT)
                
                # Проверяем статус перед raise_for_status
                if response.status_code == 400:
                    error_text = response.text
                    logger.warning(f"Ошибка 400 от {url}: {error_text}")
                    try:
                        error_json = response.json()
                        error_detail = error_json.get("error", error_text)
                        last_error = f"Ошибка API: {error_detail}"
                    except:
                        last_error = f"Ошибка формата запроса: {error_text[:100]}"
                    continue
                
                response.raise_for_status()
                data = response.json()
                
                translated_text = data.get("translatedText", "")
                
                if not translated_text:
                    logger.warning(f"Пустой перевод от {url}")
                    last_error = "Получен пустой перевод"
                    continue
                
                detected_lang = source_mapped
                if "detectedLanguage" in data:
                    detected_lang = data.get("detectedLanguage", {}).get("language", source_mapped)
                
                result = {
                    "success": True,
                    "original_text": text,
                    "translated_text": translated_text,
                    "source_lang": detected_lang,
                    "target_lang": target_mapped
                }
                
                logger.info(f"Перевод выполнен успешно через LibreTranslate {url}")
                return result
                
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 400:
                    try:
                        error_json = e.response.json()
                        error_detail = error_json.get("error", e.response.text)
                        last_error = f"Ошибка API: {error_detail}"
                    except:
                        last_error = f"HTTP 400: {e.response.text[:100]}"
                    continue
                else:
                    last_error = f"HTTP ошибка {e.response.status_code}"
                    continue
            except requests.exceptions.RequestException as e:
                logger.warning(f"Ошибка подключения к {url}: {str(e)}")
                last_error = f"Ошибка подключения: {str(e)}"
                continue
        
        # Если все методы не сработали, возвращаем ошибку
        return {
            "success": False,
            "error": f"Не удалось выполнить перевод через доступные API. {last_error if last_error else 'Все серверы недоступны или требуют авторизации'}"
        }
        
    except requests.exceptions.Timeout:
        logger.error(f"Таймаут при переводе текста")
        return {
            "success": False,
            "error": "Таймаут при запросе к LibreTranslate API"
        }
    except Exception as e:
        logger.error(f"Неожиданная ошибка при переводе текста: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Ошибка при переводе текста: {str(e)}"
        }


def get_supported_crypto_list() -> List[str]:
    """Получить список популярных криптовалют"""
    return [
        "bitcoin", "ethereum", "binancecoin", "ripple", "cardano",
        "solana", "dogecoin", "polkadot", "polygon", "litecoin",
        "chainlink", "stellar", "tron", "avalanche", "cosmos"
    ]


def get_supported_languages() -> Dict[str, str]:
    """Получить список поддерживаемых языков для перевода"""
    return {
        "auto": "Автоопределение",
        "en": "Английский",
        "ru": "Русский",
        "es": "Испанский",
        "fr": "Французский",
        "de": "Немецкий",
        "it": "Итальянский",
        "pt": "Португальский",
        "zh": "Китайский",
        "ja": "Японский",
        "ko": "Корейский",
        "ar": "Арабский"
    }

