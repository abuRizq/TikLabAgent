"""Agent configuration via pydantic-settings."""

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class RouterConnection(BaseModel):
    """Router SSH connection parameters."""

    host: str = "localhost"
    port: int = 22
    username: str = "admin"
    password: str = ""
    ssh_key_path: str | None = None
    connect_timeout: int = 10


class AgentSettings(BaseSettings):
    """Application settings with TIKLAB_ environment prefix."""

    model_config = {"env_prefix": "TIKLAB_"}

    router: RouterConnection = Field(
        default_factory=lambda: RouterConnection(host="localhost", port=22)
    )
    llm_model: str = "openai:gpt-4o"
    llm_api_key: str = ""
    approval_expiry_seconds: int = 600
    max_explore_iterations: int = 3
    default_confidence_threshold: float = 0.80
    reconnect_timeout_seconds: int = 60
    db_path: str = "tiklab_agent.db"
    artifacts_dir: str = "artifacts"
    host: str = "127.0.0.1"
    port: int = 8400
    debug: bool = False
