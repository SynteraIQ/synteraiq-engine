import logging
import os
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database URL from environment variable
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/synteraiq_engine"
)

# Create SQLAlchemy engine with PostgreSQL-specific configuration
if DATABASE_URL.startswith("postgresql"):
    # PostgreSQL configuration for both development and production
    engine = create_engine(
        DATABASE_URL,
        pool_size=int(os.getenv("DB_POOL_SIZE", "10")),  # Configurable pool size
        max_overflow=int(
            os.getenv("DB_MAX_OVERFLOW", "20")
        ),  # Configurable max overflow
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "30")),
        pool_recycle=int(
            os.getenv("DB_POOL_RECYCLE", "1800")
        ),  # Recycle connections every 30 minutes
        pool_pre_ping=True,  # Verify connections before use
        echo=os.getenv("DB_ECHO", "False").lower()
        == "true",  # Set to True for SQL debugging
    )
    logger.info(
        f"Using PostgreSQL database: {DATABASE_URL.split('@')[1] if '@' in DATABASE_URL else DATABASE_URL}"
    )
else:
    # SQLite configuration (fallback for development)
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
    logger.info(f"Using SQLite database: {DATABASE_URL}")

# Create SessionLocal class
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create Base class with metadata that allows table redefinition
metadata = MetaData()
Base = declarative_base(metadata=metadata)


def get_db() -> Generator:
    """Dependency to get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_db_connection():
    """Test database connection and log the result"""
    db = SessionLocal()
    try:
        # Execute a simple query to test the connection
        result = db.execute(text("SELECT 1")).scalar()
        logger.info(f"Database connection successful. Result: {result}")
        return True
    except Exception as e:
        logger.error(f"Database connection failed: {str(e)}")
        return False
    finally:
        db.close()


def create_tables():
    """Create all tables in the database"""
    print("Tables registered with Base.metadata:", list(Base.metadata.tables.keys()))
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created successfully")


def drop_tables():
    """Drop all tables in the database"""
    Base.metadata.drop_all(bind=engine)
    logger.info("Database tables dropped successfully")


# Test connection on module load
if __name__ == "__main__":
    test_db_connection()
else:
    # Only test connection when not running tests
    if not os.getenv("TESTING"):
        test_db_connection()
