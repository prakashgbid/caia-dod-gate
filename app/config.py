"""Runtime configuration — env-driven, per stolution 12-factor."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DOD_GATE_", env_file=".env", extra="ignore")

    # Reused stolution services (per stolution-reuse-doctrine).
    # NB: real deployed container names on the stolution box (not the generic
    # names used in the design doc). Verified 2026-08-16.
    evidence_store_url: str = "http://stolution-evidence-store:8080"
    live_verify_runner_url: str = "http://stolution-live-verify-runner:8080"
    factory_otel_endpoint: str = "http://factory-otel:4318"
    opa_url: str = "http://caia-opa:8181"

    # Jira (used only for read-only context lookup when the webhook payload is thin).
    jira_base_url: str = "https://thivaan.atlassian.net"
    jira_token_vault_path: str = "secret/stolution/prod/atlassian"

    # GitHub app for check-runs.
    github_app_id: str = ""
    github_installation_id: str = ""
    github_private_key_vault_path: str = "secret/stolution/prod/github-app-dod-gate"

    # Freshness window — evidence older than this fails MISSING even if it passed.
    evidence_max_age_seconds: int = 24 * 60 * 60

    # Ports.
    api_port: int = 9108
    metrics_port: int = 9109

    # Enforcement toggle. Should be always True in prod; False lets us shadow-deploy first.
    enforce: bool = True

    # Logging.
    log_level: str = "INFO"


settings = Settings()
