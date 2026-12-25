
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    Base class inherited by all database models.
    SQLAlchemy uses this class to maintain
    metadata about our database tables.
    """
    pass
