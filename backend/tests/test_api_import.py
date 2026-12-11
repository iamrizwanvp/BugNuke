import pytest
from backend.api_import import inspect, APIImportError

def test_openapi_preview_is_safe_and_lists_operations():
    result = inspect({"openapi": "3.0.3", "paths": {"/orders": {"get": {"operationId": "listOrders"}, "post": {}}}})
    assert result["format"] == "openapi"
    assert [item["method"] for item in result["operations"]] == ["GET", "POST"]

def test_postman_preview_does_not_execute_scripts():
    result = inspect({"info": {"schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"}, "item": [{"name": "health", "request": {"method": "GET", "url": "https://example.test/health"}, "event": [{"listen": "test", "script": {"exec": ["throw new Error()"]}}]}]})
    assert result["format"] == "postman"
    assert result["operations"][0]["method"] == "GET"

def test_unsupported_api_source_is_rejected():
    with pytest.raises(APIImportError):
        inspect({"swagger": "2.0", "paths": {}})
