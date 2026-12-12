from drf_spectacular.openapi import AutoSchema
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.types import OpenApiTypes


class ActiveJWTScheme(OpenApiAuthenticationExtension):
    target_class = "portal.authentication.ActiveJWT"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}


class PortalSchema(AutoSchema):
    def get_operation_id(self):
        operation = super().get_operation_id()
        if self.path.endswith("/recommendations/jobs/{id}/"):
            return operation + "_detail"
        return operation

    def get_request_serializer(self):
        return getattr(self.view, "request_serializer", None) or (
            super().get_request_serializer() if hasattr(self.view, "serializer_class") else OpenApiTypes.OBJECT)

    def get_response_serializers(self):
        return getattr(self.view, "response_serializer", None) or (
            super().get_response_serializers() if hasattr(self.view, "serializer_class") else OpenApiTypes.OBJECT)
