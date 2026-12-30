-- SwanNews PostgreSQL 18 initialization script
-- Run as a PostgreSQL superuser (e.g., postgres) via psql or pgAdmin:
--   psql -U postgres -h 127.0.0.1 -p 5432 -f backend/scripts/init_postgres.sql
--
-- Note: CREATE DATABASE cannot run inside a transaction block.

-- 1. Create the news database (skip if it already exists)
SELECT 'CREATE DATABASE news ENCODING ''UTF8'''
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'news')\gexec

-- 2. Optional: create a dedicated least-privilege application role instead of using `postgres`.
--    Uncomment and replace CHANGE_ME_STRONG_PASSWORD before running.
--
-- DO $$
-- BEGIN
--     IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'swannews_app') THEN
--         CREATE ROLE swannews_app WITH LOGIN PASSWORD 'CHANGE_ME_STRONG_PASSWORD';
--     END IF;
-- END
-- $$;
--
-- GRANT ALL PRIVILEGES ON DATABASE news TO swannews_app;
-- \c news
-- GRANT ALL ON SCHEMA public TO swannews_app;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO swannews_app;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO swannews_app;
