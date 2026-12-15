from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+psycopg://sonasetu:sonasetu@db:5432/sonasetu"
    STORAGE_DIR: str = "/data/blobs"
    PUBLIC_BASE_URL: str = "http://localhost:8000"
    TOOLS_API_KEY: str = ""
    ADMIN_KEY: str = ""

    LYZR_API_KEY: str = ""
    LYZR_BASE_URL: str = "https://agent-prod.studio.lyzr.ai"
    LYZR_AGENT_ORDER: str = ""
    LYZR_AGENT_VOICE_INTENT: str = ""
    LYZR_AGENT_WASTAGE_EXPLAINER: str = ""
    LYZR_AGENT_SLIP_READER: str = ""
    LYZR_AGENT_SETTLEMENT: str = ""
    LYZR_AGENT_COMPLIANCE: str = ""
    LYZR_AGENT_CAFE: str = ""
    LYZR_TIMEOUT_S: int = 8

    SPEECH_ENGINE: str = "sarvam"
    SARVAM_API_KEY: str = ""

    WHATSAPP_ENABLED: bool = False
    WHATSAPP_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""          # checks the X-Hub-Signature-256 of every webhook call, when set
    WHATSAPP_API_VERSION: str = "v21.0"

    PASSPORT_SIGNING_KEY_B64: str = ""
    DEMO_SAFE_MODE: str = "auto"


settings = Settings()
