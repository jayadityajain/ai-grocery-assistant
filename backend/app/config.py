"""All settings in one place. Values come from environment variables or backend/.env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchor files to the backend folder, so it does not matter which folder the server is started from.
BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # The AI goes through a LiteLLM proxy that speaks the OpenAI API. Both values live ONLY in backend/.env (git-ignored).
    # Without them everything except the chat still works.
    litellm_api_key: str = ""
    litellm_base_url: str = ""
    llm_model_default: str = "claude-haiku-5-5"
    llm_model_fallback: str = "claude-sonnet-5-5"  # only when the default model fails
    # Approximate USD per million tokens (input, output). Edit when the proxy prices change.
    llm_price_default: tuple[float, float] = (0.11, 0.55)
    llm_price_fallback: tuple[float, float] = (2.75, 11.0)
    # Proxy limits: 10 requests a minute and 2 at the same time. We stay a little under.
    llm_requests_per_minute: int = 9
    llm_max_parallel: int = 2
    llm_max_tool_steps: int = 5
    llm_max_output_tokens: int = 4000  # a week of dinners is about 2,000
    history_turns: int = 10
    # The app has no logins, so these limits hold for the whole app.
    chat_turns_per_minute: int = 12
    daily_usd: float = 1.0

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'larder.db').as_posix()}"


settings = Settings()
