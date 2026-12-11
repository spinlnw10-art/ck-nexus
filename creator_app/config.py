from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from creator_app.access_guard import is_loopback_host, is_placeholder_secret, is_runtime_secret

RUNTIME_ROOT = Path.cwd()
KNOWN_ENVIRONMENTS = frozenset({"development", "test", "staging", "production"})


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(
    value: str | None,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    try:
        parsed = int(value) if value is not None else default
    except ValueError:
        parsed = default
    return max(minimum, min(parsed, maximum))


@dataclass(frozen=True, slots=True)
class Settings:
    app_name: str = "CK-NEXUS Creator Edition"
    app_version: str = "0.2.0"
    environment: str = "development"
    openai_model: str = "gpt-5.6-sol"
    openai_tracing_enabled: bool = False
    provider_local_first: bool = True
    provider_allow_cloud: bool = False
    provider_max_attempts: int = 3
    provider_failure_threshold: int = 2
    provider_circuit_cooldown_seconds: int = 30
    provider_timeout_seconds: int = 90
    credential_vault_enabled: bool = False
    credential_vault_path: Path = RUNTIME_ROOT / "data" / "credential-vault.db"
    credential_vault_key_configured: bool = False
    ollama_enabled: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    ollama_num_ctx: int = 4096
    ollama_num_predict: int = 256
    database_url: str = ""
    session_database_url: str = ""
    database_path: Path = RUNTIME_ROOT / "data" / "cknexus.db"
    mock_ai: bool = False
    access_token: str = ""
    bind_host: str = "127.0.0.1"
    max_prompt_chars: int = 8_000
    history_limit: int = 30
    rate_limit_per_minute: int = 10
    run_timeout_seconds: int = 90
    max_request_bytes: int = 65_536
    email_gateway_enabled: bool = False
    email_database_url: str = ""
    email_database_path: Path | None = None
    email_webhook_token: str = ""
    email_lease_seconds: int = 300
    github_token: str = ""
    github_repo: str = ""
    github_api_base: str = "https://api.github.com"
    slack_bot_token: str = ""
    slack_api_base: str = "https://slack.com/api"
    google_drive_access_token: str = ""
    google_drive_api_base: str = "https://www.googleapis.com/drive/v3"
    integration_timeout_seconds: int = 5
    gmail_oauth_enabled: bool = False
    gmail_redirect_uri: str = ""
    gmail_send_enabled: bool = False
    github_app_enabled: bool = False
    github_api_version: str = "2026-03-10"
    dev_team_enabled: bool = True
    dev_team_web_search_enabled: bool = True
    dev_team_max_turns: int = 8
    dev_architect_model: str = ""
    dev_research_model: str = ""
    dev_designer_model: str = ""
    dev_builder_model: str = ""
    dev_reviewer_model: str = ""
    agnes_enabled: bool = True
    agnes_ledger_path: Path = RUNTIME_ROOT / "data" / "agnes-ledger.jsonl"
    agnes_max_parallel_skills: int = 5
    agnes_sandbox_enabled: bool = False
    agnes_phase3_enabled: bool = False
    agnes_redis_url: str = ""
    agnes_cgroup_root: Path = Path("/sys/fs/cgroup")
    agnes_sandbox_root: Path = RUNTIME_ROOT / "data" / "agnes-sandbox"
    agnes_sandbox_repository_root: Path = RUNTIME_ROOT
    connector_fabric_enabled: bool = False
    connector_registry_path: Path = RUNTIME_ROOT / "data" / "connector-registry.json"
    connector_evidence_path: Path = RUNTIME_ROOT / "data" / "connector-evidence.jsonl"
    connector_timeout_seconds: int = 8
    development_status_root: Path | None = None

    @classmethod
    def from_env(cls) -> Settings:
        configured_root = os.getenv("CKNEXUS_HOME", "").strip()
        runtime_root = Path(configured_root).expanduser() if configured_root else Path.cwd()
        runtime_root = runtime_root.resolve()
        # Load the private Termux provider-key file only when it is a regular,
        # user-owned file with no group/other permissions. Never print its values.
        provider_key_file = Path.home() / ".config" / "ck-nexus" / "provider-keys.env"
        try:
            key_stat = provider_key_file.stat(follow_symlinks=False)
        except FileNotFoundError:
            key_stat = None
        if key_stat is not None:
            if (
                not stat.S_ISREG(key_stat.st_mode)
                or key_stat.st_uid != os.getuid()
                or stat.S_IMODE(key_stat.st_mode) & 0o077
            ):
                raise RuntimeError("Private provider-key file permissions or ownership are unsafe.")
            load_dotenv(provider_key_file, override=False)
        load_dotenv(runtime_root / ".env.local", override=False)
        database_value = os.getenv("CKNEXUS_DATABASE_PATH", "data/cknexus.db")
        database_path = Path(database_value)
        if not database_path.is_absolute():
            database_path = runtime_root / database_path

        vault_database_value = os.getenv("CKNEXUS_VAULT_PATH", "data/credential-vault.db").strip()
        credential_vault_path = Path(vault_database_value)
        if not credential_vault_path.is_absolute():
            credential_vault_path = runtime_root / credential_vault_path

        email_database_value = os.getenv("CKNEXUS_EMAIL_DATABASE_PATH", "").strip()
        if email_database_value:
            email_database_path = Path(email_database_value).expanduser()
            if not email_database_path.is_absolute():
                email_database_path = runtime_root / email_database_path
        else:
            email_database_path = database_path

        database_url = os.getenv("CKNEXUS_DATABASE_URL", "").strip()
        session_database_url = os.getenv("CKNEXUS_SESSION_DATABASE_URL", "").strip()
        if not session_database_url and database_url.startswith("postgresql://"):
            session_database_url = "postgresql+asyncpg://" + database_url.removeprefix(
                "postgresql://"
            )
        elif not session_database_url and database_url.startswith("postgres://"):
            session_database_url = "postgresql+asyncpg://" + database_url.removeprefix(
                "postgres://"
            )

        agnes_ledger_value = os.getenv(
            "CKNEXUS_AGNES_LEDGER_PATH", "data/agnes-ledger.jsonl"
        ).strip()
        agnes_ledger_path = Path(agnes_ledger_value)
        if not agnes_ledger_path.is_absolute():
            agnes_ledger_path = runtime_root / agnes_ledger_path
        agnes_sandbox_root_value = os.getenv(
            "CKNEXUS_AGNES_SANDBOX_ROOT", "data/agnes-sandbox"
        ).strip()
        agnes_sandbox_root = Path(agnes_sandbox_root_value)
        if not agnes_sandbox_root.is_absolute():
            agnes_sandbox_root = runtime_root / agnes_sandbox_root
        agnes_repo_value = os.getenv("CKNEXUS_AGNES_SANDBOX_REPOSITORY_ROOT", "").strip()
        agnes_sandbox_repository_root = (
            Path(agnes_repo_value).expanduser() if agnes_repo_value else runtime_root
        ).resolve()
        connector_registry_value = os.getenv(
            "CKNEXUS_CONNECTOR_REGISTRY_PATH", "data/connector-registry.json"
        ).strip()
        connector_registry_path = Path(connector_registry_value)
        if not connector_registry_path.is_absolute():
            connector_registry_path = runtime_root / connector_registry_path
        connector_evidence_value = os.getenv(
            "CKNEXUS_CONNECTOR_EVIDENCE_PATH", "data/connector-evidence.jsonl"
        ).strip()
        connector_evidence_path = Path(connector_evidence_value)
        if not connector_evidence_path.is_absolute():
            connector_evidence_path = runtime_root / connector_evidence_path

        configured = cls(
            development_status_root=runtime_root if configured_root else None,
            environment=(
                os.getenv("CKNEXUS_ENVIRONMENT", "development").strip().lower() or "development"
            ),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-5.6-sol"),
            openai_tracing_enabled=_as_bool(
                os.getenv("CKNEXUS_OPENAI_TRACING_ENABLED"), default=False
            ),
            provider_local_first=_as_bool(os.getenv("CKNEXUS_PROVIDER_LOCAL_FIRST"), default=True),
            provider_allow_cloud=_as_bool(os.getenv("CKNEXUS_PROVIDER_ALLOW_CLOUD"), default=False),
            provider_max_attempts=_as_int(
                os.getenv("CKNEXUS_PROVIDER_MAX_ATTEMPTS"),
                default=3,
                minimum=1,
                maximum=8,
            ),
            provider_failure_threshold=_as_int(
                os.getenv("CKNEXUS_PROVIDER_FAILURE_THRESHOLD"),
                default=2,
                minimum=1,
                maximum=10,
            ),
            provider_circuit_cooldown_seconds=_as_int(
                os.getenv("CKNEXUS_PROVIDER_CIRCUIT_COOLDOWN_SECONDS"),
                default=30,
                minimum=0,
                maximum=3600,
            ),
            provider_timeout_seconds=_as_int(
                os.getenv("CKNEXUS_PROVIDER_TIMEOUT_SECONDS"),
                default=90,
                minimum=5,
                maximum=600,
            ),
            credential_vault_enabled=_as_bool(os.getenv("CKNEXUS_VAULT_ENABLED"), default=False),
            credential_vault_path=credential_vault_path,
            credential_vault_key_configured=_is_runtime_secret(os.getenv("CKNEXUS_VAULT_KEY", "")),
            ollama_enabled=_as_bool(os.getenv("CKNEXUS_OLLAMA_ENABLED"), default=False),
            ollama_base_url=(
                os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip()
                or "http://127.0.0.1:11434"
            ),
            ollama_model=os.getenv("OLLAMA_MODEL", "").strip(),
            ollama_num_ctx=_as_int(
                os.getenv("CKNEXUS_OLLAMA_NUM_CTX"), default=4096, minimum=2048, maximum=8192
            ),
            ollama_num_predict=_as_int(
                os.getenv("CKNEXUS_OLLAMA_NUM_PREDICT"), default=256, minimum=64, maximum=1024
            ),
            database_url=database_url,
            session_database_url=session_database_url,
            database_path=database_path,
            mock_ai=_as_bool(os.getenv("CKNEXUS_MOCK_AI"), default=False),
            access_token=os.getenv("CKNEXUS_ACCESS_TOKEN", ""),
            bind_host=os.getenv("CKNEXUS_HOST", "127.0.0.1").strip() or "127.0.0.1",
            max_prompt_chars=_as_int(
                os.getenv("CKNEXUS_MAX_PROMPT_CHARS"),
                default=8_000,
                minimum=500,
                maximum=50_000,
            ),
            history_limit=_as_int(
                os.getenv("CKNEXUS_HISTORY_LIMIT"),
                default=30,
                minimum=1,
                maximum=100,
            ),
            rate_limit_per_minute=_as_int(
                os.getenv("CKNEXUS_RATE_LIMIT_PER_MINUTE"),
                default=10,
                minimum=1,
                maximum=1_000,
            ),
            run_timeout_seconds=_as_int(
                os.getenv("CKNEXUS_RUN_TIMEOUT_SECONDS"),
                default=90,
                minimum=10,
                maximum=600,
            ),
            max_request_bytes=_as_int(
                os.getenv("CKNEXUS_MAX_REQUEST_BYTES"),
                default=65_536,
                minimum=8_192,
                maximum=1_048_576,
            ),
            email_database_url=os.getenv("CKNEXUS_EMAIL_DATABASE_URL", "").strip(),
            email_gateway_enabled=_as_bool(
                os.getenv("CKNEXUS_EMAIL_GATEWAY_ENABLED"), default=False
            ),
            email_database_path=email_database_path,
            email_webhook_token=os.getenv("CKNEXUS_EMAIL_WEBHOOK_TOKEN", ""),
            email_lease_seconds=_as_int(
                os.getenv("CKNEXUS_EMAIL_LEASE_SECONDS"),
                default=300,
                minimum=30,
                maximum=3_600,
            ),
            github_token=os.getenv("GITHUB_TOKEN", "").strip(),
            github_repo=os.getenv("GITHUB_REPO", "").strip(),
            github_api_base=os.getenv("GITHUB_API_BASE", "https://api.github.com").strip()
            or "https://api.github.com",
            slack_bot_token=os.getenv("SLACK_BOT_TOKEN", "").strip(),
            slack_api_base=os.getenv("SLACK_API_BASE", "https://slack.com/api").strip()
            or "https://slack.com/api",
            google_drive_access_token=os.getenv("GOOGLE_DRIVE_ACCESS_TOKEN", "").strip(),
            google_drive_api_base=os.getenv(
                "GOOGLE_DRIVE_API_BASE", "https://www.googleapis.com/drive/v3"
            ).strip()
            or "https://www.googleapis.com/drive/v3",
            integration_timeout_seconds=_as_int(
                os.getenv("CKNEXUS_INTEGRATION_TIMEOUT_SECONDS"),
                default=5,
                minimum=1,
                maximum=30,
            ),
            gmail_oauth_enabled=_as_bool(os.getenv("CKNEXUS_GMAIL_OAUTH_ENABLED"), default=False),
            gmail_redirect_uri=os.getenv("GMAIL_REDIRECT_URI", "").strip(),
            gmail_send_enabled=_as_bool(os.getenv("CKNEXUS_GMAIL_SEND_ENABLED"), default=False),
            github_app_enabled=_as_bool(os.getenv("CKNEXUS_GITHUB_APP_ENABLED"), default=False),
            github_api_version=(
                os.getenv("GITHUB_API_VERSION", "2026-03-10").strip() or "2026-03-10"
            ),
            dev_team_enabled=_as_bool(os.getenv("CKNEXUS_DEV_TEAM_ENABLED"), default=True),
            dev_team_web_search_enabled=_as_bool(
                os.getenv("CKNEXUS_DEV_TEAM_WEB_SEARCH"), default=True
            ),
            dev_team_max_turns=_as_int(
                os.getenv("CKNEXUS_DEV_TEAM_MAX_TURNS"),
                default=8,
                minimum=2,
                maximum=20,
            ),
            dev_architect_model=os.getenv("CKNEXUS_MODEL_ARCHITECT", "").strip(),
            dev_research_model=os.getenv("CKNEXUS_MODEL_RESEARCH", "").strip(),
            dev_designer_model=os.getenv("CKNEXUS_MODEL_DESIGNER", "").strip(),
            dev_builder_model=os.getenv("CKNEXUS_MODEL_BUILDER", "").strip(),
            dev_reviewer_model=os.getenv("CKNEXUS_MODEL_REVIEWER", "").strip(),
            agnes_enabled=_as_bool(os.getenv("CKNEXUS_AGNES_ENABLED"), default=True),
            agnes_ledger_path=agnes_ledger_path,
            agnes_max_parallel_skills=_as_int(
                os.getenv("CKNEXUS_AGNES_MAX_PARALLEL_SKILLS"),
                default=5,
                minimum=1,
                maximum=12,
            ),
            agnes_sandbox_enabled=_as_bool(
                os.getenv("CKNEXUS_AGNES_SANDBOX_ENABLED"), default=False
            ),
            agnes_phase3_enabled=_as_bool(os.getenv("CKNEXUS_AGNES_PHASE3_ENABLED"), default=False),
            agnes_redis_url=os.getenv("CKNEXUS_AGNES_REDIS_URL", "").strip(),
            agnes_cgroup_root=Path(
                os.getenv("CKNEXUS_AGNES_CGROUP_ROOT", "/sys/fs/cgroup").strip() or "/sys/fs/cgroup"
            )
            .expanduser()
            .resolve(),
            agnes_sandbox_root=agnes_sandbox_root,
            agnes_sandbox_repository_root=agnes_sandbox_repository_root,
            connector_fabric_enabled=_as_bool(
                os.getenv("CKNEXUS_CONNECTOR_FABRIC_ENABLED"), default=False
            ),
            connector_registry_path=connector_registry_path,
            connector_evidence_path=connector_evidence_path,
            connector_timeout_seconds=_as_int(
                os.getenv("CKNEXUS_CONNECTOR_TIMEOUT_SECONDS"),
                default=8,
                minimum=1,
                maximum=60,
            ),
        )
        configured.validate_startup()
        return configured

    def validate_startup(self) -> None:
        """Fail closed for authentication invariants.

        Network exposure is decided by the bind address, never by the environment name:
        any non-loopback bind requires a real access token in every environment, a
        placeholder token is always refused, and unknown environment names are refused.
        Loopback-only development stays usable without a token. Production additionally
        requires every enabled integration secret.
        """
        if self.environment not in KNOWN_ENVIRONMENTS:
            allowed = ", ".join(sorted(KNOWN_ENVIRONMENTS))
            raise RuntimeError(
                f"Startup blocked: unknown CKNEXUS_ENVIRONMENT {self.environment!r}; "
                f"use one of {allowed}."
            )
        if is_placeholder_secret(self.access_token):
            raise RuntimeError(
                "Startup blocked: CKNEXUS_ACCESS_TOKEN is a placeholder; configure a real secret."
            )
        if not is_loopback_host(self.bind_host) and not is_runtime_secret(self.access_token):
            raise RuntimeError(
                f"Startup blocked: CKNEXUS_HOST={self.bind_host!r} is not loopback; "
                "configure CKNEXUS_ACCESS_TOKEN or bind to 127.0.0.1."
            )
        if self.environment != "production":
            return

        missing: list[str] = []
        if not _is_runtime_secret(self.access_token):
            missing.append("CKNEXUS_ACCESS_TOKEN")
        if self.email_gateway_enabled and not _is_runtime_secret(self.email_webhook_token):
            missing.append("CKNEXUS_EMAIL_WEBHOOK_TOKEN")
        if self.gmail_oauth_enabled or self.github_app_enabled:
            if not self.credential_vault_enabled:
                missing.append("CKNEXUS_VAULT_ENABLED")
            if not self.credential_vault_key_configured:
                missing.append("CKNEXUS_VAULT_KEY")
        if missing:
            names = ", ".join(missing)
            raise RuntimeError(f"Production startup blocked: configure secure values for {names}.")

    @property
    def openai_key_configured(self) -> bool:
        return bool(os.getenv("OPENAI_API_KEY", "").strip())


def _is_runtime_secret(value: str) -> bool:
    return is_runtime_secret(value)
