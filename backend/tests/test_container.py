"""The container wires Phase 1 infra adapters for env=local, selects the LLM by
llm_provider (independently of infra), and never imports cloud SDKs when local."""
from app.adapters.llm.gemini_provider import GeminiProvider
from app.adapters.llm.local_llm_provider import LocalLLMProvider
from app.adapters.semantic.json_semantic_store import JSONSemanticStore
from app.adapters.storage.local_file_storage import LocalFileStorage
from app.adapters.warehouse.duckdb_warehouse import DuckDBWarehouse
from app.config.container import Container
from app.config.settings import Settings


def _local_settings(tmp_path, **over) -> Settings:
    return Settings(
        env="local",
        local_storage_dir=str(tmp_path / "storage"),
        local_semantic_dir=str(tmp_path / "sem"),
        duckdb_path=str(tmp_path / "wh.duckdb"),
        **over,
    )


def test_container_wires_local_infra(tmp_path):
    c = Container(_local_settings(tmp_path, llm_provider="local"))
    assert isinstance(c.file_storage, LocalFileStorage)
    assert isinstance(c.warehouse, DuckDBWarehouse)
    assert isinstance(c.semantic_store, JSONSemanticStore)
    assert isinstance(c.llm, LocalLLMProvider)


def test_local_infra_with_gemini_llm(tmp_path):
    # the headline combination: local DuckDB/files + Gemini via API key
    c = Container(_local_settings(tmp_path, llm_provider="gemini",
                                  gemini_api_key="dummy", llm_model="gemini-2.5-flash"))
    assert isinstance(c.warehouse, DuckDBWarehouse)   # infra stays local
    assert isinstance(c.llm, GeminiProvider)          # llm is Gemini
    assert c.llm._model == "gemini-2.5-flash"


def test_gemini_requires_api_key(tmp_path):
    import pytest
    c = Container(_local_settings(tmp_path, llm_provider="gemini", gemini_api_key=""))
    with pytest.raises(ValueError):
        _ = c.llm


def test_container_caches_instances(tmp_path):
    c = Container(_local_settings(tmp_path, llm_provider="local"))
    assert c.warehouse is c.warehouse
    assert c.file_storage is c.file_storage


def test_gcp_branch_is_not_imported_for_local(tmp_path, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "google.cloud", None)
    c = Container(_local_settings(tmp_path, llm_provider="local"))
    _ = (c.file_storage, c.warehouse, c.semantic_store)
