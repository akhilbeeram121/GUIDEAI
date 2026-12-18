"""drf-spectacular post-processing: document the response envelope for every operation."""

from __future__ import annotations


def wrap_responses_in_envelope(result, generator, request, public):
    components = result.setdefault("components", {}).setdefault("schemas", {})
    components.setdefault(
        "ApiError",
        {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "message": {"type": "string"},
                "field": {"type": "string"},
            },
            "required": ["code", "message"],
        },
    )
    for path_item in result.get("paths", {}).values():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            for status_code, response in operation.get("responses", {}).items():
                content = response.get("content", {})
                json_content = content.get("application/json")
                if json_content is None:
                    continue
                inner = json_content.get("schema", {})
                json_content["schema"] = {
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                        "status": {"type": "string", "enum": ["success", "error"]},
                        "data": inner if str(status_code).startswith("2") else {"nullable": True},
                        "warnings": {"type": "array", "items": {}},
                        "errors": {"type": "array", "items": {"$ref": "#/components/schemas/ApiError"}},
                    },
                    "required": ["request_id", "status", "data", "warnings", "errors"],
                }
    return result


from drf_spectacular.extensions import OpenApiAuthenticationExtension  # noqa: E402
from drf_spectacular.openapi import AutoSchema  # noqa: E402
from drf_spectacular.types import OpenApiTypes  # noqa: E402


class SessionAuthentication401Scheme(OpenApiAuthenticationExtension):
    target_class = "apps.common.auth.SessionAuthentication401"
    name = "cookieAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "apiKey", "in": "cookie", "name": "sessionid", "description": "Django session cookie. Unsafe methods also need the X-CSRFToken header."}


class GuidAIAutoSchema(AutoSchema):
    """APIViews without serializers are documented as generic JSON objects instead of logging errors."""

    def _get_serializer(self):
        view = self.view
        if not hasattr(view, "get_serializer") and not getattr(view, "serializer_class", None):
            return None
        return super()._get_serializer()

    def get_response_serializers(self):
        result = super().get_response_serializers()
        return OpenApiTypes.OBJECT if result is None else result
