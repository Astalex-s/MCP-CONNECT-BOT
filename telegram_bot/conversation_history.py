import sqlite3
import json
from typing import List, Dict, Optional
from datetime import datetime
import logging

logger = logging.getLogger("telegram_bot.conversation_history")

# Максимальное количество сообщений в истории для каждого пользователя
MAX_HISTORY_MESSAGES = 20


class ConversationHistory:
    """Класс для управления историей диалогов пользователей"""
    
    def __init__(self, db_path: str = "conversation_history.db"):
        self.db_path = db_path
        self.init_database()
    
    def get_connection(self):
        """Получить соединение с базой данных"""
        return sqlite3.connect(self.db_path)
    
    def init_database(self):
        """Инициализировать базу данных и создать таблицу"""
        logger.info(f"Инициализация базы данных истории диалогов: {self.db_path}")
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Создать таблицу для истории сообщений
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conversation_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    metadata TEXT
                )
            """)
            
            # Создать индекс для быстрого поиска по user_id
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_user_id ON conversation_history(user_id)
            """)
            
            # Создать индекс для сортировки по времени
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp ON conversation_history(user_id, timestamp)
            """)
            
            conn.commit()
            logger.info("База данных истории диалогов инициализирована")
        except Exception as e:
            logger.error(f"Ошибка при инициализации БД истории: {str(e)}", exc_info=True)
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def add_message(self, user_id: int, role: str, content: str, metadata: Optional[Dict] = None):
        """
        Добавить сообщение в историю диалога
        
        Args:
            user_id: ID пользователя Telegram
            role: Роль отправителя ('user', 'assistant', 'system', 'tool')
            content: Текст сообщения
            metadata: Дополнительные метаданные (опционально)
        """
        logger.debug(f"Добавление сообщения в историю: user_id={user_id}, role={role}, content_length={len(content)}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            metadata_json = json.dumps(metadata) if metadata else None
            
            cursor.execute("""
                INSERT INTO conversation_history (user_id, role, content, metadata)
                VALUES (?, ?, ?, ?)
            """, (user_id, role, content, metadata_json))
            
            conn.commit()
            
            # Очистить старые сообщения, если их слишком много
            self._cleanup_old_messages(user_id, cursor)
            conn.commit()
            
            logger.debug(f"Сообщение добавлено в историю для user_id={user_id}")
        except Exception as e:
            logger.error(f"Ошибка при добавлении сообщения в историю: {str(e)}", exc_info=True)
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()
    
    def _cleanup_old_messages(self, user_id: int, cursor):
        """Удалить старые сообщения, оставив только последние MAX_HISTORY_MESSAGES"""
        try:
            # Получить количество сообщений пользователя
            cursor.execute("SELECT COUNT(*) FROM conversation_history WHERE user_id = ?", (user_id,))
            count = cursor.fetchone()[0]
            
            if count > MAX_HISTORY_MESSAGES:
                # Удалить самые старые сообщения
                delete_count = count - MAX_HISTORY_MESSAGES
                cursor.execute("""
                    DELETE FROM conversation_history
                    WHERE id IN (
                        SELECT id FROM conversation_history
                        WHERE user_id = ?
                        ORDER BY timestamp ASC
                        LIMIT ?
                    )
                """, (user_id, delete_count))
                logger.debug(f"Удалено {delete_count} старых сообщений для user_id={user_id}")
        except Exception as e:
            logger.error(f"Ошибка при очистке старых сообщений: {str(e)}", exc_info=True)
    
    def get_history(self, user_id: int, limit: Optional[int] = None) -> List[Dict]:
        """
        Получить историю диалога пользователя
        
        Args:
            user_id: ID пользователя Telegram
            limit: Максимальное количество сообщений (если None, используется MAX_HISTORY_MESSAGES)
        
        Returns:
            Список сообщений в формате для OpenAI API
        """
        logger.debug(f"Получение истории диалога для user_id={user_id}, limit={limit}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            limit_value = limit or MAX_HISTORY_MESSAGES
            
            cursor.execute("""
                SELECT role, content, metadata
                FROM conversation_history
                WHERE user_id = ?
                ORDER BY timestamp ASC
                LIMIT ?
            """, (user_id, limit_value))
            
            rows = cursor.fetchall()
            
            history = []
            for row in rows:
                role, content, metadata_json = row
                message = {
                    "role": role,
                    "content": content
                }
                
                # Если есть метаданные, добавить их
                if metadata_json:
                    try:
                        metadata = json.loads(metadata_json)
                        # Для tool messages
                        if metadata.get("tool_call_id"):
                            message["tool_call_id"] = metadata["tool_call_id"]
                        if metadata.get("name"):
                            message["name"] = metadata["name"]
                        # Сохраняем метаданные для восстановления структуры
                        if metadata:
                            message["metadata"] = metadata
                    except json.JSONDecodeError:
                        pass
                
                history.append(message)
            
            logger.debug(f"Получено {len(history)} сообщений из истории для user_id={user_id}")
            return history
        except Exception as e:
            logger.error(f"Ошибка при получении истории диалога: {str(e)}", exc_info=True)
            return []
        finally:
            if conn:
                conn.close()
    
    def clear_history(self, user_id: int):
        """Очистить историю диалога пользователя"""
        logger.info(f"Очистка истории диалога для user_id={user_id}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute("DELETE FROM conversation_history WHERE user_id = ?", (user_id,))
            conn.commit()
            
            logger.info(f"История диалога очищена для user_id={user_id}")
        except Exception as e:
            logger.error(f"Ошибка при очистке истории: {str(e)}", exc_info=True)
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()
    
    def get_user_count(self) -> int:
        """Получить количество уникальных пользователей в базе"""
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute("SELECT COUNT(DISTINCT user_id) FROM conversation_history")
            count = cursor.fetchone()[0]
            
            return count or 0
        except Exception as e:
            logger.error(f"Ошибка при подсчете пользователей: {str(e)}", exc_info=True)
            return 0
        finally:
            if conn:
                conn.close()
    
    def get_message_count(self, user_id: int) -> int:
        """Получить количество сообщений пользователя"""
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute("SELECT COUNT(*) FROM conversation_history WHERE user_id = ?", (user_id,))
            count = cursor.fetchone()[0]
            
            return count or 0
        except Exception as e:
            logger.error(f"Ошибка при подсчете сообщений: {str(e)}", exc_info=True)
            return 0
        finally:
            if conn:
                conn.close()

