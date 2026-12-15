from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.core.contracts import DataAccessScope, UserContext, UserRole

CONNECTION = UUID(int=1)
DEMO_TENANT = UUID(int=101)


class Auth(BaseSettings):
    """Single demo database. Only the server defines the analyst's scope."""
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    dev_auth: bool = False
    demo_sql: bool = False
    jwt_secret: SecretStr | None = None
    jwt_issuer: str = 'trsql'
    jwt_audience: str = 'trsql-api'

    async def authenticate(self, request: Request) -> None:
        header = request.headers.get('authorization')
        denied = HTTPException(401, 'Oturum doğrulanamadı.', headers={'WWW-Authenticate': 'Bearer'})
        if header is None and self.dev_auth:
            user_id = UUID(int=201)
        else:
            scheme, _, token = (header or '').partition(' ')
            key = self.jwt_secret.get_secret_value() if self.jwt_secret else ''
            if scheme.lower() != 'bearer' or not token or len(key.encode()) < 32:
                raise denied
            try:
                claims = jwt.decode(
                    token, key, algorithms=['HS256'], issuer=self.jwt_issuer,
                    audience=self.jwt_audience,
                    options={'require': ['exp', 'iat', 'sub', 'tenant_id']},
                )
                user_id = UUID(str(claims['sub']))
                tenant = UUID(str(claims['tenant_id']))
            except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
                raise denied from None
            if tenant != DEMO_TENANT:
                raise HTTPException(403, 'Şirket yetkisi yok.')
        request.state.user = UserContext(
            user_id=user_id, email=f'{user_id}@demo.invalid', role=UserRole.ANALYST,
            scope=DataAccessScope(tenant_id=DEMO_TENANT, allowed_schemas=['public'],
                                  allowed_tables=['musteriler', 'satislar'], max_rows=500),
        )
