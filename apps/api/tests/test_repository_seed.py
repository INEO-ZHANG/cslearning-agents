from app.data.repository import InMemoryRepository


def test_in_memory_repository_seeds_learning_resources():
    repository = InMemoryRepository()

    resources = repository.list_resources()

    assert len(resources) >= 12
    assert any(resource.tags == ["variables"] for resource in resources)
    assert any("recursion" in resource.tags for resource in resources)
