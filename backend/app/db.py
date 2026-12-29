from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool
from .config import settings


class Base(DeclarativeBase):
    pass


database_url = make_url(settings().database_url)
is_sqlite = database_url.get_backend_name() == "sqlite"
is_supabase_transaction_pooler = (
    (database_url.host or "").endswith(".pooler.supabase.com") and database_url.port == 6543
)
connect_args = {"check_same_thread": False} if is_sqlite else (
    {"prepare_threshold": None} if is_supabase_transaction_pooler else {}
)
if database_url.get_backend_name() == "postgresql" and "connect_timeout" not in database_url.query:
    connect_args["connect_timeout"] = 4
engine_kwargs = {"connect_args": connect_args}
if is_sqlite or is_supabase_transaction_pooler:
    engine_kwargs["poolclass"] = NullPool
else:
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_size"] = 20
    engine_kwargs["max_overflow"] = 10
    engine_kwargs["pool_timeout"] = 4

engine = create_engine(database_url, **engine_kwargs)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as db:
        yield db
