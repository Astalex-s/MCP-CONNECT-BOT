from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
import uvicorn
import time

from tools import MCP_TOOLS, execute_tool
from logger_config import setup_logger

# Настройка логирования
logger = setup_logger()

app = FastAPI(title="Product MCP Server", version="1.0.0")

# Настройка CORS для разрешения запросов от бота
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Middleware для логирования всех HTTP запросов"""
    start_time = time.time()
    
    # Логируем входящий запрос
    logger.info(f"Входящий запрос: {request.method} {request.url.path}")
    
    try:
        response = await call_next(request)
        process_time = time.time() - start_time
        
        # Логируем ответ
        logger.info(
            f"Ответ: {request.method} {request.url.path} - "
            f"Статус: {response.status_code} - "
            f"Время обработки: {process_time:.3f}с"
        )
        
        return response
    except Exception as e:
        process_time = time.time() - start_time
        logger.error(
            f"Ошибка при обработке запроса {request.method} {request.url.path}: {str(e)}",
            exc_info=True
        )
        raise


class ToolCallRequest(BaseModel):
    name: str
    arguments: Dict[str, Any] = {}


class ToolCallResponse(BaseModel):
    success: bool
    result: Any = None
    error: Optional[str] = None
    message: Optional[str] = None


@app.get("/")
def root():
    """Корневой endpoint"""
    logger.debug("Запрос к корневому endpoint")
    return {
        "name": "product-mcp",
        "version": "1.0.0",
        "description": "MCP Server для управления товарами"
    }


@app.get("/tools")
def list_tools():
    """Получить список всех доступных MCP инструментов"""
    logger.info(f"Запрос списка инструментов. Доступно инструментов: {len(MCP_TOOLS)}")
    return {
        "tools": MCP_TOOLS
    }


@app.post("/tools/call", response_model=ToolCallResponse)
def call_tool(request: ToolCallRequest):
    """Вызвать MCP инструмент"""
    logger.info(f"Вызов инструмента: {request.name} с аргументами: {request.arguments}")
    
    # Проверить, существует ли инструмент
    tool_exists = any(tool["name"] == request.name for tool in MCP_TOOLS)
    if not tool_exists:
        logger.warning(f"Попытка вызвать несуществующий инструмент: {request.name}")
        raise HTTPException(
            status_code=404,
            detail=f"Инструмент '{request.name}' не найден"
        )
    
    try:
        # Выполнить инструмент
        result = execute_tool(request.name, request.arguments)
        
        if not result.get("success"):
            error_msg = result.get("error", "Ошибка выполнения инструмента")
            logger.error(f"Ошибка выполнения инструмента {request.name}: {error_msg}")
            raise HTTPException(
                status_code=400,
                detail=error_msg
            )
        
        logger.info(f"Инструмент {request.name} выполнен успешно: {result.get('message', '')}")
        return ToolCallResponse(
            success=True,
            result=result.get("result"),
            message=result.get("message")
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Неожиданная ошибка при выполнении инструмента {request.name}: {str(e)}",
            exc_info=True
        )
        raise HTTPException(
            status_code=500,
            detail=f"Внутренняя ошибка сервера: {str(e)}"
        )


@app.get("/health")
def health_check():
    """Проверка здоровья сервера"""
    logger.debug("Проверка здоровья сервера")
    return {"status": "ok"}


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("Запуск MCP сервера на http://localhost:8000")
    logger.info(f"Доступные инструменты ({len(MCP_TOOLS)}):")
    for tool in MCP_TOOLS:
        logger.info(f"  - {tool['name']}: {tool['description']}")
    logger.info("=" * 60)
    
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000)
    except KeyboardInterrupt:
        logger.info("Получен сигнал остановки сервера")
    except Exception as e:
        logger.critical(f"Критическая ошибка при запуске сервера: {str(e)}", exc_info=True)
        raise
    finally:
        logger.info("MCP сервер остановлен")

