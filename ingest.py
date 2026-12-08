import os
from datetime import datetime, timezone
import hvac
import httpx
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker

# 1. Fetch secrets from HashiCorp Vault
VAULT_ADDR = os.getenv("VAULT_ADDR", "http://127.0.0.1:8200")
VAULT_TOKEN = os.getenv("VAULT_TOKEN", "root")

client = hvac.Client(url=VAULT_ADDR, token=VAULT_TOKEN)
secret_response = client.secrets.kv.v2.read_secret_version(
    path="weather-app", mount_point="secret"
)
secrets = secret_response["data"]["data"]

# 2. Configure PostgreSQL via SQLAlchemy
db_url = (
    f"postgresql+psycopg2://{secrets['db_user']}:{secrets['db_password']}"
    f"@{secrets['db_host']}:{secrets['db_port']}/{secrets['db_name']}"
)
engine = create_engine(db_url)
Base = declarative_base()

class WeatherRecord(Base):
    __tablename__ = "weather_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    city = Column(String, nullable=False)
    latitude = Column(Float)
    longitude = Column(Float)
    temp_c = Column(Float)
    humidity = Column(Integer)
    wind_kph = Column(Float)
    condition = Column(String)
    recorded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)

# 3. Fetch weather data & insert into DB
def ingest_weather(location: str = "17.3850,78.4867"):
    url = f"{secrets['weather_base_url']}/current.json"
    params = {"key": secrets["weather_api_key"], "q": location, "aqi": "no"}

    with httpx.Client(timeout=10.0) as http_client:
        response = http_client.get(url, params=params)
        response.raise_for_status()
        payload = response.json()

    record = WeatherRecord(
        city=payload["location"]["name"],
        latitude=payload["location"]["lat"],
        longitude=payload["location"]["lon"],
        temp_c=payload["current"]["temp_c"],
        humidity=payload["current"]["humidity"],
        wind_kph=payload["current"]["wind_kph"],
        condition=payload["current"]["condition"]["text"],
    )

    with Session() as session:
        session.add(record)
        session.commit()
        print(f"Inserted record for {record.city}: {record.temp_c}°C ({record.condition})")

if __name__ == "__main__":
    ingest_weather()