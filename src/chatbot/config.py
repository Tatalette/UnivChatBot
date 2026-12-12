from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # IA
    llm_url: str
    llm_model: str
    embeddings_url: str
    embeddings_model: str
    embeddings_dim: int = 3584
    rerank_url: str = ""  # vide = rerank par similarité d'embeddings
    rerank_model: str = ""

    # DB
    database_url: str

    # GLPI
    glpi_url: str
    glpi_app_token: str
    glpi_user_token: str

    # Pipeline
    # KB : au-dessus de similarity_threshold, réponse acceptée directement ;
    # entre kb_candidate_threshold et similarity_threshold, le LLM vérifie
    # qu'une fiche traite bien le même problème ; en dessous, recherche web.
    similarity_threshold: float = 0.92
    kb_candidate_threshold: float = 0.65
    kb_judge_top_k: int = 3
    # Relecture : questions en attente regroupées / fiche KB proche signalée
    review_similar_threshold: float = 0.80
    review_kb_threshold: float = 0.70
    kb_top_k: int = 5
    web_top_n: int = 5
    rerank_top_k: int = 3
    llm_timeout: float = 200.0
    http_timeout: float = 30.0


settings = Settings()


def http_timeout(read: float | None = None):
    """Timeout httpx : connexion courte (5 s) pour détecter vite un VPN
    coupé, lecture longue pour laisser le LLM générer."""
    import httpx

    return httpx.Timeout(read or settings.http_timeout, connect=5.0)