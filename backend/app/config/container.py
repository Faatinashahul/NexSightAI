"""Composition root (Dependency Injection).

The ONLY module that imports concrete adapters. Use-cases and agents receive
ports from here and never construct infrastructure themselves. Switching from
local to GCP is `DIOS_ENV=gcp` — no business-logic file changes.

Adapters are imported inside the factory branches so selecting "local" never
triggers an import of the cloud SDKs (and vice-versa). Instances are cached so
the DuckDB connection / GCS client is created once.
"""
from __future__ import annotations

from functools import cached_property

from app.config.settings import Settings, get_settings
from app.ports import AnalyticsWarehouse, FileStorage, LLMProvider, SemanticStore


class Container:
    def __init__(self, settings: Settings | None = None):
        self._s = settings or get_settings()

    @property
    def settings(self) -> Settings:
        return self._s

    @cached_property
    def file_storage(self) -> FileStorage:
        if self._s.env == "local":
            from app.adapters.storage.local_file_storage import LocalFileStorage
            return LocalFileStorage(self._s.local_storage_dir)
        from app.adapters.storage.gcs_file_storage import GCSFileStorage
        return GCSFileStorage(self._s.gcp_project, self._s.gcs_bucket)

    @cached_property
    def warehouse(self) -> AnalyticsWarehouse:
        if self._s.env == "local":
            from app.adapters.warehouse.duckdb_warehouse import DuckDBWarehouse
            return DuckDBWarehouse(self._s.duckdb_path)
        from app.adapters.warehouse.bigquery_warehouse import BigQueryWarehouse
        return BigQueryWarehouse(self._s.gcp_project, self._s.bq_dataset,
                                 self._s.bq_location,
                                 max_bytes_billed=self._s.bq_max_bytes_billed_gb * 1024 ** 3)

    @cached_property
    def semantic_store(self) -> SemanticStore:
        if self._s.env == "local":
            from app.adapters.semantic.json_semantic_store import JSONSemanticStore
            return JSONSemanticStore(self._s.local_semantic_dir)
        from app.adapters.semantic.firestore_semantic_store import FirestoreSemanticStore
        return FirestoreSemanticStore(self._s.gcp_project)

    @cached_property
    def llm(self) -> LLMProvider:
        # Chosen by llm_provider, INDEPENDENT of infra env. Local DuckDB can run
        # with Gemini; cloud BigQuery can run with Vertex — any combination works.
        provider = self._s.llm_provider
        if provider == "local":
            from app.adapters.llm.local_llm_provider import LocalLLMProvider
            return LocalLLMProvider(self._s.local_llm_base_url, self._s.local_llm_model,
                                    self._s.local_llm_api_key)
        from app.adapters.llm.gemini_provider import GeminiProvider
        if provider == "vertex":
            return GeminiProvider(model=self._s.llm_model, use_vertex=True,
                                  project=self._s.gcp_project,
                                  location=self._s.vertex_location)
        return GeminiProvider(model=self._s.llm_model, api_key=self._s.gemini_api_key)

    # --- use-cases (assembled from ports above) ---

    @cached_property
    def ingestion_service(self):
        from app.application.ingestion_service import IngestionService
        from app.application.records import IngestionRecordRepository
        from app.application.validation import ValidationEngine
        return IngestionService(
            storage=self.file_storage,
            warehouse=self.warehouse,
            records=IngestionRecordRepository(self.file_storage),
            validator=ValidationEngine(),
        )

    @cached_property
    def alert_repo(self):
        from app.application.alerts import AlertRepository
        return AlertRepository(self.file_storage)

    @cached_property
    def alert_agent(self):
        from app.application.alerts import AlertAgent
        return AlertAgent(self.warehouse, self.dataset_service, self.alert_repo)

    @cached_property
    def alert_criteria(self):
        from app.application.alert_criteria import AlertCriteriaAgent
        return AlertCriteriaAgent(self.sql_agent)

    @cached_property
    def root_cause(self):
        from app.application.root_cause import RootCauseAgent
        return RootCauseAgent(self.warehouse, self.dataset_service)

    @cached_property
    def recommender(self):
        from app.application.recommendation import RecommendationAgent
        return RecommendationAgent(self.llm)

    @cached_property
    def url_ingestion(self):
        from app.application.url_ingestion import UrlIngestionService, httpx_fetcher
        return UrlIngestionService(self.ingestion_service, httpx_fetcher())

    @cached_property
    def records(self):
        from app.application.records import IngestionRecordRepository
        return IngestionRecordRepository(self.file_storage)

    @cached_property
    def schema_service(self):
        from app.application.schema_service import SchemaUnderstandingService
        return SchemaUnderstandingService(
            warehouse=self.warehouse, llm=self.llm, store=self.semantic_store)

    @cached_property
    def sql_agent(self):
        from app.application.sql_agent import SqlAgent
        return SqlAgent(warehouse=self.warehouse, llm=self.llm, store=self.semantic_store)

    @cached_property
    def planner(self):
        from app.application.planner import PlannerAgent
        return PlannerAgent(llm=self.llm, store=self.semantic_store)

    @cached_property
    def dashboard_service(self):
        from app.application.dashboard_service import DashboardDraftService
        return DashboardDraftService(planner=self.planner, sql_agent=self.sql_agent,
                                     warehouse=self.warehouse)

    @cached_property
    def dashboard_repo(self):
        from app.application.dashboard_repository import DashboardRepository
        return DashboardRepository(self.file_storage)

    @cached_property
    def group_repo(self):
        from app.application.group_repository import GroupRepository
        return GroupRepository(self.file_storage)

    @cached_property
    def dataset_service(self):
        from app.application.dataset_service import DatasetService
        return DatasetService(records=self.records, groups=self.group_repo,
                              schema=self.schema_service, semantics=self.semantic_store)

    @cached_property
    def assistant(self):
        from app.application.assistant import AssistantService
        return AssistantService(sql_agent=self.sql_agent, warehouse=self.warehouse,
                                insight=self.widget_insight)

    @cached_property
    def dashboard_creator(self):
        from app.application.dashboard_creator import DashboardCreator
        return DashboardCreator(drafts=self.dashboard_service, repo=self.dashboard_repo)

    @cached_property
    def runtime_renderer(self):
        # deterministic path: warehouse + repo only, NO llm
        from app.application.runtime_renderer import RuntimeRenderer
        return RuntimeRenderer(warehouse=self.warehouse, repo=self.dashboard_repo)

    @cached_property
    def widget_builder(self):
        from app.application.widget_builder import WidgetBuilder
        return WidgetBuilder(warehouse=self.warehouse)

    @cached_property
    def decision_builder(self):
        from app.application.decision_builder import DecisionBuilder
        return DecisionBuilder(llm=self.llm)

    @cached_property
    def widget_insight(self):
        from app.application.explainer import WidgetInsight
        return WidgetInsight(llm=self.llm)

    @cached_property
    def dashboard_editor(self):
        from app.application.dashboard_editor import DashboardEditor
        return DashboardEditor(repo=self.dashboard_repo, builder=self.widget_builder,
                               datasets=self.dataset_service, sql_agent=self.sql_agent,
                               warehouse=self.warehouse, decision_builder=self.decision_builder)


_container: Container | None = None


def get_container() -> Container:
    """FastAPI dependency: one shared container per process."""
    global _container
    if _container is None:
        _container = Container()
    return _container
