# Multi-functional Python Media Server

Многофункциональный сервер для управления медиафайлами с CLI и Web GUI.

## Возможности

- **CLI интерфейс** - полное управление через командную строку
- **Web GUI** - современный веб-интерфейс для браузерного управления
- **Автоматическая категоризация** - изображения, видео, аудио, документы
- **Извлечение метаданных** - размеры изображений, длительность аудио (при наличии Pillow и mutagen)
- **Поиск файлов** - по имени, пути и метаданным
- **Сканирование директорий** - рекурсивное добавление файлов
- **Экспорт/Импорт** - резервное копирование базы данных в JSON
- **Хеширование файлов** - SHA256 для идентификации дубликатов

## Установка

```bash
# Опционально: установить зависимости для расширенной функциональности
pip install Pillow mutagen
```

## Использование

### Команды CLI

```bash
# Показать справку
python media_server.py --help

# Добавить файл
python media_server.py add /path/to/file.jpg

# Сканировать директорию
python media_server.py scan /path/to/media --recursive

# Показать статистику
python media_server.py stats

# Список файлов
python media_server.py list
python media_server.py list --category images

# Поиск файлов
python media_server.py search "vacation"

# Удалить файл из базы
python media_server.py remove /path/to/file.jpg

# Запустить веб-сервер
python media_server.py serve --port 8080

# Экспорт базы данных
python media_server.py export backup.json

# Импорт базы данных
python media_server.py import backup.json
```

### Веб-интерфейс

1. Запустите сервер:
   ```bash
   python media_server.py serve --port 8000
   ```

2. Откройте в браузере: `http://localhost:8000`

3. Возможности веб-интерфейса:
   - Просмотр статистики по типам файлов
   - Фильтрация по категориям (изображения, видео, аудио, документы)
   - Поиск файлов
   - Добавление файлов и сканирование директорий
   - Удаление файлов из базы
   - Журнал операций

## API Endpoints

Веб-сервер предоставляет REST API:

- `GET /api/files` - список всех файлов
- `GET /api/files?category=images` - файлы по категории
- `GET /api/search?q=query` - поиск файлов
- `GET /api/stats` - статистика базы
- `GET /api/categories` - список категорий
- `POST /api/add` - добавить файл `{ "path": "/path/to/file" }`
- `POST /api/remove` - удалить файл `{ "path": "/path/to/file" }`
- `POST /api/scan` - сканировать директорию `{ "dir": "/path", "recursive": true }`

## Структура проекта

```
media_server.py    # Основной файл сервера
media_db.json      # База данных (создается автоматически)
```

## Примеры использования

### Быстрое сканирование медиатеки

```bash
python media_server.py scan ~/Pictures --recursive
python media_server.py scan ~/Music --recursive
python media_server.py serve --port 8080
```

### Резервное копирование

```bash
# Экспорт
python media_server.py export backup_2024.json

# Импорт на другом компьютере
python media_server.py import backup_2024.json
```

### Поиск дубликатов по хешу

```python
# Используйте API или экспортируйте базу для анализа
python media_server.py export temp.json
# Проанализируйте temp.json для поиска одинаковых хешей
```

## Требования

- Python 3.7+
- Опционально: Pillow (для метаданных изображений)
- Опционально: mutagen (для метаданных аудио)

## Лицензия

MIT License
