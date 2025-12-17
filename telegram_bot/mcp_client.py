import requests
from typing import Dict, Any, List, Optional
import logging
from config import MCP_SERVER_URL

# Настройка логирования
logger = logging.getLogger("telegram_bot.mcp_client")


class MCPClient:
    """Клиент для взаимодействия с MCP сервером"""
    
    def __init__(self, server_url: str = MCP_SERVER_URL):
        self.server_url = server_url.rstrip('/')
    
    def list_tools(self) -> List[Dict]:
        """Получить список доступных инструментов"""
        logger.debug(f"Запрос списка инструментов с {self.server_url}/tools")
        try:
            response = requests.get(f"{self.server_url}/tools", timeout=5)
            response.raise_for_status()
            data = response.json()
            tools = data.get("tools", [])
            logger.info(f"Получено инструментов: {len(tools)}")
            return tools
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка подключения при получении списка инструментов: {str(e)}")
            return []
        except Exception as e:
            logger.error(f"Ошибка при получении списка инструментов: {str(e)}", exc_info=True)
            return []
    
    def call_tool(self, tool_name: str, arguments: Dict[str, Any] = None) -> Dict[str, Any]:
        """Вызвать MCP инструмент"""
        if arguments is None:
            arguments = {}
        
        logger.debug(f"Вызов инструмента {tool_name} с аргументами: {arguments}")
        
        try:
            response = requests.post(
                f"{self.server_url}/tools/call",
                json={
                    "name": tool_name,
                    "arguments": arguments
                },
                timeout=10
            )
            response.raise_for_status()
            result = response.json()
            logger.debug(f"Инструмент {tool_name} выполнен успешно")
            return result
        except requests.exceptions.Timeout:
            error_msg = f"Таймаут при вызове инструмента {tool_name}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": f"Таймаут подключения к MCP серверу"
            }
        except requests.exceptions.ConnectionError as e:
            error_msg = f"Ошибка подключения к MCP серверу: {str(e)}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": f"Не удалось подключиться к MCP серверу. Убедитесь, что сервер запущен."
            }
        except requests.exceptions.HTTPError as e:
            error_msg = f"HTTP ошибка при вызове инструмента {tool_name}: {e.response.status_code} - {e.response.text}"
            logger.error(error_msg)
            
            # Пытаемся извлечь детали ошибки из JSON ответа
            try:
                error_detail = e.response.json().get("detail", "")
                if error_detail:
                    return {
                        "success": False,
                        "error": error_detail
                    }
            except (ValueError, KeyError):
                pass
            
            # Если не удалось извлечь детали, возвращаем общее сообщение
            return {
                "success": False,
                "error": f"Ошибка сервера: {e.response.status_code}"
            }
        except requests.exceptions.RequestException as e:
            error_msg = f"Ошибка запроса при вызове инструмента {tool_name}: {str(e)}"
            logger.error(error_msg)
            return {
                "success": False,
                "error": f"Ошибка подключения к MCP серверу: {str(e)}"
            }
        except Exception as e:
            error_msg = f"Неожиданная ошибка при выполнении инструмента {tool_name}: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return {
                "success": False,
                "error": f"Ошибка выполнения инструмента: {str(e)}"
            }
    
    def health_check(self) -> bool:
        """Проверить доступность MCP сервера"""
        logger.debug(f"Проверка здоровья MCP сервера: {self.server_url}/health")
        try:
            response = requests.get(f"{self.server_url}/health", timeout=3)
            is_healthy = response.status_code == 200
            if is_healthy:
                logger.debug("MCP сервер доступен")
            else:
                logger.warning(f"MCP сервер вернул статус: {response.status_code}")
            return is_healthy
        except Exception as e:
            logger.debug(f"MCP сервер недоступен: {str(e)}")
            return False

