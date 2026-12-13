-- Шаг 1. Создание базы данных.
-- Выполняется под суперпользователем (например, postgres), подключившись к служебной базе postgres:
--   psql -U postgres -f sql/01_create_database.sql
CREATE DATABASE music_catalog WITH ENCODING 'UTF8';
