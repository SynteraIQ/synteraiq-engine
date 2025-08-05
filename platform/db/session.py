from contextlib import contextmanager
from .engine import SessionLocal

@contextmanager
def Session():
    """Provide a transactional scope for DB operations."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except:
        session.rollback()
        raise
    finally:
        session.close()
