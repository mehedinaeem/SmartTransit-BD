from drf_spectacular.extensions import OpenApiAuthenticationExtension


class DeviceKeyScheme(OpenApiAuthenticationExtension):
    target_class = "apps.devices.authentication.DeviceKeyAuthentication"
    name = "DeviceKeyAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey", "in": "header", "name": "X-Device-Key",
            "description": "Public device key UUID followed by a dot and the provisioned secret. Browser sessions do not authenticate hardware.",
        }
