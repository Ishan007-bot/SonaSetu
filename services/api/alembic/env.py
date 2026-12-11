from alembic import context
from sqlalchemy import create_engine

from app.config import settings

# Tests pass their own database URL through config.attributes["url"].
url = context.config.attributes.get("url") or settings.DATABASE_URL

engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
