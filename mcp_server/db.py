import sqlite3
import random
from typing import List, Dict, Optional
import logging

# Настройка логирования
logger = logging.getLogger("mcp_server.db")

# Категории товаров для генерации тестовых данных
CATEGORIES = [
    "Электроника", "Одежда", "Продукты питания", "Бытовая техника",
    "Книги", "Спорт", "Красота", "Автотовары", "Мебель", "Игрушки"
]

# Примеры названий товаров по категориям
PRODUCT_NAMES = {
    "Электроника": ["Смартфон", "Ноутбук", "Планшет", "Наушники", "Клавиатура", "Мышь", "Монитор", "Принтер", "Камера", "Портативная колонка"],
    "Одежда": ["Футболка", "Джинсы", "Куртка", "Платье", "Обувь", "Шапка", "Перчатки", "Рубашка", "Брюки", "Свитер"],
    "Продукты питания": ["Хлеб", "Молоко", "Яйца", "Мясо", "Рыба", "Овощи", "Фрукты", "Сыр", "Йогурт", "Сок"],
    "Бытовая техника": ["Холодильник", "Стиральная машина", "Пылесос", "Микроволновка", "Чайник", "Утюг", "Фен", "Блендер", "Кофеварка", "Тостер"],
    "Книги": ["Роман", "Детектив", "Фантастика", "Учебник", "Энциклопедия", "Словарь", "Атлас", "Журнал", "Комикс", "Справочник"],
    "Спорт": ["Мяч", "Гантели", "Велосипед", "Скейтборд", "Ролики", "Теннисная ракетка", "Лыжи", "Сноуборд", "Спортивная форма", "Кроссовки"],
    "Красота": ["Шампунь", "Крем", "Помада", "Тушь", "Духи", "Мыло", "Гель для душа", "Маска", "Скраб", "Лосьон"],
    "Автотовары": ["Шины", "Аккумулятор", "Масло", "Фильтр", "Фары", "Дворники", "Коврики", "Чехлы", "Антифриз", "Тормозная жидкость"],
    "Мебель": ["Стол", "Стул", "Диван", "Кровать", "Шкаф", "Полка", "Тумба", "Кресло", "Комод", "Стеллаж"],
    "Игрушки": ["Кукла", "Машинка", "Конструктор", "Пазл", "Мягкая игрушка", "Настольная игра", "Кубики", "Робот", "Самолет", "Корабль"]
}


class Database:
    def __init__(self, db_path: str = "products.db"):
        self.db_path = db_path
        self.init_database()
    
    def get_connection(self):
        """Получить соединение с базой данных"""
        return sqlite3.connect(self.db_path)
    
    def init_database(self):
        """Инициализировать базу данных и создать таблицу"""
        logger.info(f"Инициализация базы данных: {self.db_path}")
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Создать таблицу products
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price REAL NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 0
                )
            """)
            logger.debug("Таблица products создана или уже существует")
            
            # Проверить, существует ли колонка quantity (миграция для существующих БД)
            cursor.execute("PRAGMA table_info(products)")
            columns = [column[1] for column in cursor.fetchall()]
            if "quantity" not in columns:
                logger.info("Добавление колонки quantity в таблицу products...")
                cursor.execute("ALTER TABLE products ADD COLUMN quantity INTEGER NOT NULL DEFAULT 0")
                logger.info("Колонка quantity успешно добавлена")
            
            # Проверить, есть ли уже данные
            cursor.execute("SELECT COUNT(*) FROM products")
            count = cursor.fetchone()[0]
            logger.info(f"Текущее количество товаров в БД: {count}")
            
            # Если таблица пустая, заполнить тестовыми данными
            if count == 0:
                logger.info("Таблица пустая, заполнение тестовыми данными...")
                self._populate_test_data(cursor)
                logger.info("Тестовые данные успешно добавлены")
            
            conn.commit()
        except Exception as e:
            logger.error(f"Ошибка при инициализации БД: {str(e)}", exc_info=True)
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def _populate_test_data(self, cursor):
        """Заполнить таблицу 100 тестовыми товарами"""
        products = []
        
        for i in range(100):
            category = random.choice(CATEGORIES)
            name_base = random.choice(PRODUCT_NAMES.get(category, ["Товар"]))
            name = f"{name_base} {i+1}"
            price = round(random.uniform(50, 10000), 2)
            quantity = random.randint(0, 100)  # Случайное количество от 0 до 100
            
            products.append((name, category, price, quantity))
        
        cursor.executemany(
            "INSERT INTO products (name, category, price, quantity) VALUES (?, ?, ?, ?)",
            products
        )
    
    def list_products(self, limit: int = 100) -> List[Dict]:
        """Получить список всех товаров"""
        logger.debug(f"Запрос списка товаров с лимитом: {limit}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute("SELECT id, name, category, price, quantity FROM products LIMIT ?", (limit,))
            rows = cursor.fetchall()
            
            products = [
                {"id": row[0], "name": row[1], "category": row[2], "price": row[3], "quantity": row[4]}
                for row in rows
            ]
            logger.debug(f"Получено товаров: {len(products)}")
            return products
        except Exception as e:
            logger.error(f"Ошибка при получении списка товаров: {str(e)}", exc_info=True)
            raise
        finally:
            if conn:
                conn.close()
    
    def find_product(self, name: str) -> List[Dict]:
        """Найти товары по совпадению имени"""
        logger.debug(f"Поиск товаров по имени: '{name}'")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute(
                "SELECT id, name, category, price, quantity FROM products WHERE name LIKE ?",
                (f"%{name}%",)
            )
            rows = cursor.fetchall()
            
            products = [
                {"id": row[0], "name": row[1], "category": row[2], "price": row[3], "quantity": row[4]}
                for row in rows
            ]
            logger.debug(f"Найдено товаров: {len(products)}")
            return products
        except Exception as e:
            logger.error(f"Ошибка при поиске товара '{name}': {str(e)}", exc_info=True)
            raise
        finally:
            if conn:
                conn.close()
    
    def add_product(self, name: str, category: str, price: float, quantity: int = 0) -> Dict:
        """Добавить новый товар"""
        logger.debug(f"Добавление товара: name={name}, category={category}, price={price}, quantity={quantity}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute(
                "INSERT INTO products (name, category, price, quantity) VALUES (?, ?, ?, ?)",
                (name, category, price, quantity)
            )
            
            product_id = cursor.lastrowid
            conn.commit()
            logger.info(f"Товар добавлен с ID: {product_id}")
            
            return {"id": product_id, "name": name, "category": category, "price": price, "quantity": quantity}
        except Exception as e:
            logger.error(f"Ошибка при добавлении товара: {str(e)}", exc_info=True)
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()
    
    def get_product_by_id(self, product_id: int) -> Optional[Dict]:
        """Получить товар по ID"""
        logger.debug(f"Поиск товара по ID: {product_id}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            cursor.execute(
                "SELECT id, name, category, price, quantity FROM products WHERE id = ?",
                (product_id,)
            )
            row = cursor.fetchone()
            
            if row:
                product = {
                    "id": row[0],
                    "name": row[1],
                    "category": row[2],
                    "price": row[3],
                    "quantity": row[4]
                }
                logger.debug(f"Товар найден: {product['name']}")
                return product
            else:
                logger.debug(f"Товар с ID {product_id} не найден")
                return None
        except Exception as e:
            logger.error(f"Ошибка при поиске товара по ID {product_id}: {str(e)}", exc_info=True)
            raise
        finally:
            if conn:
                conn.close()
    
    def find_similar_products(self, name: str, category: str = None, limit: int = 10) -> List[Dict]:
        """
        Найти похожие товары по названию и категории
        
        Args:
            name: Название товара для поиска похожих
            category: Категория для фильтрации (опционально)
            limit: Максимальное количество результатов
        
        Returns:
            Список похожих товаров
        """
        logger.debug(f"Поиск похожих товаров: name='{name}', category={category}, limit={limit}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Разбиваем название на слова для поиска
            name_words = name.lower().split()
            
            # Строим SQL запрос с поиском по словам
            if category:
                # Поиск по названию и категории
                query = """
                    SELECT id, name, category, price, quantity 
                    FROM products 
                    WHERE category = ?
                    AND (
                """
                params = [category]
                
                for i, word in enumerate(name_words):
                    if i > 0:
                        query += " OR "
                    query += "LOWER(name) LIKE ?"
                    params.append(f"%{word}%")
                
                query += ") ORDER BY CASE "
                # Приоритет: точное совпадение, затем частичное
                for i, word in enumerate(name_words):
                    query += f"WHEN LOWER(name) LIKE ? THEN {i + 1} "
                    params.append(f"%{word}%")
                query += "ELSE 999 END LIMIT ?"
                params.append(limit)
                
            else:
                # Поиск только по названию
                query = """
                    SELECT id, name, category, price, quantity 
                    FROM products 
                    WHERE (
                """
                params = []
                
                for i, word in enumerate(name_words):
                    if i > 0:
                        query += " OR "
                    query += "LOWER(name) LIKE ?"
                    params.append(f"%{word}%")
                
                query += ") ORDER BY CASE "
                # Приоритет: точное совпадение, затем частичное
                for i, word in enumerate(name_words):
                    query += f"WHEN LOWER(name) LIKE ? THEN {i + 1} "
                    params.append(f"%{word}%")
                query += "ELSE 999 END LIMIT ?"
                params.append(limit)
            
            cursor.execute(query, params)
            rows = cursor.fetchall()
            
            products = [
                {"id": row[0], "name": row[1], "category": row[2], "price": row[3], "quantity": row[4]}
                for row in rows
            ]
            logger.debug(f"Найдено похожих товаров: {len(products)}")
            return products
        except Exception as e:
            logger.error(f"Ошибка при поиске похожих товаров '{name}': {str(e)}", exc_info=True)
            raise
        finally:
            if conn:
                conn.close()
    
    def update_all_quantities(self, min_quantity: int = 1, max_quantity: int = 1000) -> int:
        """
        Обновить количество всех товаров случайными значениями больше 0
        
        Args:
            min_quantity: Минимальное значение количества (по умолчанию 1)
            max_quantity: Максимальное значение количества (по умолчанию 1000)
        
        Returns:
            Количество обновленных товаров
        """
        logger.info(f"Обновление количества всех товаров случайными значениями от {min_quantity} до {max_quantity}")
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Получаем все ID товаров
            cursor.execute("SELECT id FROM products")
            product_ids = [row[0] for row in cursor.fetchall()]
            
            if not product_ids:
                logger.warning("В базе данных нет товаров для обновления")
                return 0
            
            # Обновляем количество для каждого товара случайным значением
            updated_count = 0
            for product_id in product_ids:
                random_quantity = random.randint(min_quantity, max_quantity)
                cursor.execute(
                    "UPDATE products SET quantity = ? WHERE id = ?",
                    (random_quantity, product_id)
                )
                updated_count += 1
            
            conn.commit()
            logger.info(f"Успешно обновлено количество для {updated_count} товаров")
            return updated_count
        except Exception as e:
            logger.error(f"Ошибка при обновлении количества товаров: {str(e)}", exc_info=True)
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

