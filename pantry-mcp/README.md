# Домашние запасы — PostgreSQL MCP

Сервис запускается через общий Docker Compose в родительской папке eda.
Основная инструкция: [../README.md](../README.md).

Остатки, операции и журнал находятся в PostgreSQL, в Docker volume eda_postgres_data.
Для переноса старого учёта `migrate.py` читает `pantry.sqlite3` из каталога `LEGACY_DIR`, подключённого только для чтения.

Инструменты: pantry_status, list_stock, receive_stock, change_stock, set_stock_nutrition, calculate_stock_nutrition, stock_history, backup_pantry.
КБЖУ хранятся у партии с источником и базой расчёта в её единицах; доступны пересчёт на порцию и остаток, исправление с проверкой revision и история изменений. Формат nutrition описан в основной инструкции.
backup_pantry создаёт JSON-копию запасов в Docker volume eda_pantry_backups.
Полная копия PostgreSQL: docker compose run --rm backup из папки eda.

Проверка: docker compose build tests, затем docker compose run --rm tests.
