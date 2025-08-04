-- Synteraiq Engine Database Initialization
-- This script runs when the PostgreSQL container starts

-- Create database if it doesn't exist
SELECT 'CREATE DATABASE synteraiq_engine'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'synteraiq_engine')\gexec

-- Connect to the database
\c synteraiq_engine;

-- Create extensions if needed
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Set timezone
SET timezone = 'UTC';

-- Create a user for the application (optional)
-- CREATE USER synteraiq_user WITH PASSWORD 'synteraiq_password';
-- GRANT ALL PRIVILEGES ON DATABASE synteraiq_engine TO synteraiq_user; 