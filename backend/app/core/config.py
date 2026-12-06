from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # ========================================================
    # API KEYS
    # ========================================================

    GEMINI_API_KEY: str
    YOUTUBE_API_KEY: str
    OPENAI_API_KEY: str | None = None
    FIRECRAWL_API_KEY: str | None = None
    FIRECRAWL_BASE_URL: str = "https://api.firecrawl.dev/v1"
    E2B_API_KEY: str | None = None
    PYTHON_SANDBOX_TIMEOUT_SEC: int = 60
    CPP_SANDBOX_TIMEOUT_SEC: int = 60
    CPP_DEFAULT_COMPILER_FLAGS: str = "-std=c++20 -O2 -Wall -Wextra"

    # ========================================================
    # DATABASE
    # ========================================================

    ENVIRONMENT: str = "dev"
    DATABASE_URL: str
    PROD_DATABASE_URL: str | None = None

    # ========================================================
    # LLM & EMBEDDING MODELS
    # ========================================================

    OPENAI_MODEL: str = "gpt-5.4-mini"
    GEMINI_MODEL: str = "gemini-3.5-flash"
    EMBEDDING_PROVIDER: str = "openai"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSION: int = 768

    # ========================================================
    # LANGSMITH OBSERVABILITY
    # ========================================================

    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str | None = None
    LANGSMITH_PROJECT: str = "researchtube-local"
    LANGSMITH_AGENT_ID: str | None = None
    LANGSMITH_AGENT_ENVIRONMENT: str = "local"
    LANGSMITH_WORKSPACE_ID: str | None = None
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"
    LANGSMITH_TRACING_SAMPLING_RATE: float = 1.0

    # ========================================================
    # JWT
    # ========================================================

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours (1 day)
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7       # 7 days of inactivity
    REFRESH_TOKEN_ROTATION_GRACE_PERIOD_SEC: int = 30  # 30-second concurrency grace window

    # ========================================================
    # GOOGLE OAUTH
    # ========================================================

    GOOGLE_CLIENT_ID: str
    GOOGLE_CLIENT_SECRET: str

    # Frontend URLs
    FRONTEND_URL_DEV: str = "http://localhost:5173"
    FRONTEND_URL_PROD: str | None = None

    # ========================================================
    # EMAIL SERVICE (SMTP)
    # ========================================================

    EMAIL_PROVIDER: str = "smtp"
    EMAIL_FROM: str = "ResearchTubeAI <saketjha0324@gmail.com>"
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 15

    # SMTP Configuration (Google Gmail / custom SMTP relay)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_USE_TLS: bool = True

    # ========================================================
    # FEEDBACK TICKETING (SUPABASE S3 + GITHUB ISSUES)
    # ========================================================

    SUPABASE_S3_ENDPOINT: str | None = None
    SUPABASE_S3_REGION: str = "ap-northeast-1"
    SUPABASE_S3_ACCESS_KEY_ID: str | None = None
    SUPABASE_S3_SECRET_ACCESS_KEY: str | None = None
    SUPABASE_FEEDBACK_BUCKET: str = "feedback-attachments"
    SUPABASE_PUBLIC_STORAGE_BASE_URL: str | None = None

    # Internal attachment policy constants (configured in code, not .env)
    FEEDBACK_MAX_ATTACHMENTS: int = 3
    FEEDBACK_MAX_FILE_SIZE_MB: int = 5

    GITHUB_FEEDBACK_REPO: str | None = None
    GITHUB_FEEDBACK_TOKEN: str | None = None
    GITHUB_FEEDBACK_WEBHOOK_SECRET: str | None = None

    # ========================================================
    # CONFIG
    # ========================================================

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

    @property
    def runtime_database_url(self) -> str:
        """Return the correct DB URL based on ENVIRONMENT.

        - "dev"  → DATABASE_URL      (local Docker postgres)
        - "prod" → PROD_DATABASE_URL (Supabase / hosted postgres)
        """
        if self.ENVIRONMENT == "prod":
            if not self.PROD_DATABASE_URL:
                raise ValueError("PROD_DATABASE_URL must be set when ENVIRONMENT=prod")
            url = self.PROD_DATABASE_URL
        else:
            # dev (default)
            url = self.DATABASE_URL

        # Auto-rewrite direct Supabase URL to pooler URL if we detect the known project ref.
        # This serves as a safety fallback in environments like Vercel which lack IPv6.
        from urllib.parse import urlparse, urlunparse
        try:
            parsed = urlparse(url)
            if parsed.hostname == "db.nkinzcrzcnuvqxtncefs.supabase.co":
                password_part = f":{parsed.password}" if parsed.password else ""
                new_netloc = f"postgres.nkinzcrzcnuvqxtncefs{password_part}@aws-0-ap-northeast-1.pooler.supabase.com:6543"
                parsed = parsed._replace(netloc=new_netloc)
                url = urlunparse(parsed)
        except Exception:
            pass

        # asyncpg does not accept ssl=false (expects ssl=disable or no param)
        url = url.replace("?ssl=false", "").replace("&ssl=false", "")

        # Ensure the asyncpg driver prefix is present
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    @property
    def runtime_frontend_url(self) -> str:
        """Return the correct frontend URL based on ENVIRONMENT."""
        if self.ENVIRONMENT == "prod":
            if not self.FRONTEND_URL_PROD:
                raise ValueError("FRONTEND_URL_PROD must be set when ENVIRONMENT=prod")
            return self.FRONTEND_URL_PROD
        return self.FRONTEND_URL_DEV

settings = Settings()
