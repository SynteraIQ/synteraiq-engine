"""
Initialize Database Tables
"""

import logging
from .database import create_tables

logger = logging.getLogger(__name__)

def init_db():
    """Initialize the database - create tables only."""
    try:
        # Create tables
        create_tables()
        logger.info("Database tables created successfully")
        
    except Exception as e:
        logger.error(f"Error creating database tables: {str(e)}")
        raise

if __name__ == "__main__":
    init_db() 