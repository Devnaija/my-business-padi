from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Meta WhatsApp Cloud API
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "my_business_padi_verify_token"
    whatsapp_app_secret: str = ""
    whatsapp_api_version: str = "v21.0"
    allowed_phone_numbers: str = ""

    # Google Sheets
    google_sheet_id: str = ""
    google_worksheet_name: str = "Sales"
    google_service_account_file: str = "service_account.json"
    google_service_account_json: str = ""

    # Gemini AI (natural language fallback)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Locale / Business defaults (US)
    currency_symbol: str = "$"
    timezone: str = "America/New_York"

    @property
    def allowed_numbers_set(self) -> set[str]:
        """Return normalized set of allowed phone numbers, or empty set if unrestricted."""
        if not self.allowed_phone_numbers.strip():
            return set()
        return {
            num.strip().lstrip("+")
            for num in self.allowed_phone_numbers.split(",")
            if num.strip()
        }


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
