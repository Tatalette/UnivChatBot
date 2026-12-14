from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # ia.env (IA de la branche) est lu après .env et prend le dessus
        env_file=(".env", "ia.env"), env_file_encoding="utf-8", extra="ignore"
    )

    # IA
    llm_url: str
    llm_model: str
    # Coupe le mode raisonnement des modèles « thinking » (Qwen 3 via Ollama)
    llm_no_think: bool = False
    embeddings_url: str
    embeddings_model: str
    embeddings_dim: int = 3584
    rerank_url: str = ""  # vide = rerank par similarité d'embeddings
    rerank_model: str = ""

    # DB
    database_url: str

    # Clé partagée avec le plugin GLPI (en-tête X-Chatbot-Key), obligatoire
    chatbot_api_key: str = ""
    # Questions par utilisateur et par fenêtre (secondes) ; 0 = sans limite
    ask_rate_limit: int = 10
    ask_rate_window: float = 300.0

    # GLPI
    glpi_url: str
    glpi_app_token: str
    glpi_user_token: str
    # Import de la base de connaissances GLPI : seuls les articles de la FAQ
    # (publiés pour les utilisateurs) ; les autres peuvent être internes.
    glpi_kb_faq_only: bool = True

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
    # Moteurs ddgs interrogés en parallèle (le premier qui répond l'emporte).
    # duckduckgo, brave, mojeek, startpage ne renvoient presque jamais rien.
    web_search_backends: str = "bing,google,yahoo,yandex"
    web_search_timeout: float = 12.0
    rerank_top_k: int = 4  # nb de passages web donnés au LLM
    # Lecture des pages web (sinon : extraits du moteur seulement)
    web_fetch_pages: bool = True
    web_fetch_timeout: float = 8.0
    # Bonus de score pour les sites de confiance, sites ignorés (listes séparées
    # par des virgules ; un domaine couvre ses sous-domaines)
    web_trusted_boost: float = 0.05
    # Passages envoyés au classement par embeddings, après une présélection par
    # mots-clés (bge-m3 sur CPU : ~0,3 s par passage de 900 caractères)
    web_max_ranked_passages: int = 16
    web_trusted_domains: str = (
        "univ-corse.fr,support.microsoft.com,learn.microsoft.com,support.apple.com,"
        "support.google.com,eduroam.org,eduroam.fr,renater.fr,doc.ubuntu-fr.org,"
        "help.ubuntu.com,wiki.archlinux.org,support.mozilla.org"
    )
    web_blocked_domains: str = (
        "youtube.com,facebook.com,tiktok.com,instagram.com,pinterest.com,pinterest.fr,x.com"
    )
    llm_timeout: float = 200.0
    http_timeout: float = 30.0


    @property
    def web_search_backend_list(self) -> list[str]:
        return [b.strip() for b in self.web_search_backends.split(",") if b.strip()] or ["auto"]

    @property
    def web_trusted_domain_list(self) -> list[str]:
        return [d.strip().lower() for d in self.web_trusted_domains.split(",") if d.strip()]

    @property
    def web_blocked_domain_list(self) -> list[str]:
        return [d.strip().lower() for d in self.web_blocked_domains.split(",") if d.strip()]


settings = Settings()


def http_timeout(read: float | None = None):
    """Timeout httpx : connexion courte (5 s) pour détecter vite un VPN
    coupé, lecture longue pour laisser le LLM générer."""
    import httpx

    return httpx.Timeout(read or settings.http_timeout, connect=5.0)