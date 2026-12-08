from typing import Callable, Dict, List

from authentication.domain.enums import AuthMethod
from authentication.domain.exceptions import UnsupportedMethodError


class AuthenticationFactory:
    """Registre méthode -> stratégie. Ne contient que les méthodes activées par la configuration."""

    def __init__(self, providers: Dict[AuthMethod, Callable]):
        self._providers = dict(providers)

    def create(self, method):
        try:
            auth_method = method if isinstance(method, AuthMethod) else AuthMethod(str(method).upper())
            return self._providers[auth_method]()
        except (ValueError, KeyError):
            raise UnsupportedMethodError() from None

    def supported_methods(self) -> List[AuthMethod]:
        return list(self._providers)
