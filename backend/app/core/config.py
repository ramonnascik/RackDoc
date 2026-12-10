from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    app_name: str = "RackDoc"
    environment: str = "development"
    secret_key: str
    access_token_minutes: int = 480
    cookie_secure: bool = False
    database_url: str
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str
    bootstrap_admin_email: str = "admin@rackdoc.local"
    cors_origins: str = "http://localhost:8080,http://localhost:5173"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    @property
    def allowed_origins(self):
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]
settings = Settings()
