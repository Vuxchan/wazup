from sqlmodel import create_engine
from src.core.config import settings

engine = create_engine(
    str(settings.SQLALCHEMY_DATABASE_URI),
    pool_pre_ping=True, # replace connections that died with a database restart
    hide_parameters=True, # keep emails and messages out of error logs
    connect_args={"connect_timeout": 5}
)