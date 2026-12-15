import secrets
from time import time
from uuid import uuid4

import jwt
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from backend.api.auth import Auth, DEMO_TENANT


def client(dev, secret):
    app = FastAPI()
    auth = Auth(dev_auth=dev, jwt_secret=secret, jwt_issuer='trsql', jwt_audience='trsql-api')

    @app.get('/', dependencies=[Depends(auth.authenticate)])
    async def who(request: Request):
        return request.state.user.scope.tenant_id

    return TestClient(app)


def test_demo_user():
    with client(True, None) as api:
        assert api.get('/').json() == str(DEMO_TENANT)


def test_signed_analyst():
    key = secrets.token_hex(32)
    token = jwt.encode(dict(sub=str(uuid4()), tenant_id=str(DEMO_TENANT),
                            iss='trsql', aud='trsql-api', iat=int(time()), exp=int(time())+60),
                       key, algorithm='HS256')
    with client(False, key) as api:
        assert api.get('/').status_code == 401
        assert api.get('/', headers={'Authorization': f'Bearer {token}'}).json() == str(DEMO_TENANT)
