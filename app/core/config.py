from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Pantry Pilot Agent"
    API_V1_STR: str = "/api/v1"
    
    # Databases (Enforced to be loaded from environment/env file only)
    DATABASE_URL: str
    REDIS_HOST: str
    REDIS_PORT: int
    QDRANT_HOST: str
    QDRANT_PORT: int
    
    # AI Runtime (Enforced to be loaded from environment/env file only)
    OLLAMA_HOST: str
    PRIMARY_MODEL: str
    VISION_MODEL: str
    ADVANCED_MODEL: str
    EMBEDDING_MODEL: str
    GROQ_API_KEY: str = ""
    MISTRAL_OCR_API_KEY: str = ""
    
    # Swiggy MCP (Enforced to be loaded from environment/env file only)
    SWIGGY_INSTAMART_MCP_URL: str
    SWIGGY_FOOD_MCP_URL: str
    SWIGGY_DINEOUT_MCP_URL: str
    SWIGGY_ACCESS_TOKEN: str = ""
    SWIGGY_ACCESS_TOKEN_EXPIRES_AT: int = 0
    
    # Langfuse Observability (Optional)
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = ""

    # Pydantic v2 Settings Configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

settings = Settings()
