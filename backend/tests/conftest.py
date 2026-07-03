import pytest
import pytest_asyncio
import uuid
import datetime
import json
from fastapi import Request, Depends
from src.main import app
from src.database.connection import get_db_connection
from src.security.tenant import verify_tenant_isolation
from src.security.auth import get_current_user
from src.security.context import get_security_context, set_security_context
from httpx import AsyncClient

# In-memory database lists to simulate simple mock DB queries
MOCK_DB_STATE = {
    "dashboards": [],
    "dashboard_cards": [],
    "kpis": [],
    "audit_logs": []
}

@pytest.fixture(autouse=True)
def clean_mock_db():
    MOCK_DB_STATE["dashboards"].clear()
    MOCK_DB_STATE["dashboard_cards"].clear()
    MOCK_DB_STATE["kpis"].clear()
    MOCK_DB_STATE["audit_logs"].clear()

class MockCursor:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    async def execute(self, query: str, params: tuple = None):
        return await self.conn.execute(query, params)

class MockDbConnection:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    def cursor(self, **kwargs):
        return MockCursor(self)

    async def commit(self):
        pass

    async def rollback(self):
        pass

    async def execute_and_fetch_one(self, query: str, params: tuple = None):
        query_upper = query.upper()
        if "INSERT INTO DASHBOARDS" in query_upper:
            # params: (account_id, name, description, layout)
            account_id, name, description, layout = params
            row = {
                "id": uuid.uuid4(),
                "account_id": uuid.UUID(account_id) if isinstance(account_id, str) else account_id,
                "name": name,
                "description": description,
                "layout": json.loads(layout) if isinstance(layout, str) else layout,
                "created_at": datetime.datetime.now(),
                "updated_at": datetime.datetime.now()
            }
            MOCK_DB_STATE["dashboards"].append(row)
            return row
            
        elif "INSERT INTO KPI_DEFINITIONS" in query_upper:
            # params: (account_id, name, description, dataset_id, metric_type, metric_column, filters)
            account_id, name, description, dataset_id, metric_type, metric_column, filters = params
            row = {
                "id": uuid.uuid4(),
                "account_id": uuid.UUID(account_id) if isinstance(account_id, str) else account_id,
                "name": name,
                "description": description,
                "dataset_id": uuid.UUID(dataset_id) if isinstance(dataset_id, str) else dataset_id,
                "metric_type": metric_type,
                "metric_column": metric_column,
                "filters": json.loads(filters) if isinstance(filters, str) else filters,
                "created_at": datetime.datetime.now(),
                "updated_at": datetime.datetime.now()
            }
            MOCK_DB_STATE["kpis"].append(row)
            return row

        elif "SELECT" in query_upper and "FROM KPI_DEFINITIONS" in query_upper:
            # e.g., get_kpi where id = %s
            kpi_id = params[1] if len(params) > 1 else params[0]
            kpi_id = uuid.UUID(kpi_id) if isinstance(kpi_id, str) else kpi_id
            for k in MOCK_DB_STATE["kpis"]:
                if k["id"] == kpi_id:
                    return k
            return None

        elif "SELECT" in query_upper and "FROM DASHBOARDS" in query_upper and "ID =" in query_upper:
            acc_id = params[0]
            db_id = params[1] if len(params) > 1 else params[0]
            acc_id = uuid.UUID(acc_id) if isinstance(acc_id, str) else acc_id
            db_id = uuid.UUID(db_id) if isinstance(db_id, str) else db_id
            for d in MOCK_DB_STATE["dashboards"]:
                if d["id"] == db_id:
                    if len(params) > 1 and d["account_id"] != acc_id:
                        return None
                    return d
            return None
            
        return None

    async def execute_and_fetch_all(self, query: str, params: tuple = None):
        query_upper = query.upper()
        if "SELECT" in query_upper and "FROM DASHBOARDS" in query_upper and "ACCOUNT_ID =" in query_upper:
            acc_id = params[0]
            acc_id = uuid.UUID(acc_id) if isinstance(acc_id, str) else acc_id
            return [d for d in MOCK_DB_STATE["dashboards"] if d["account_id"] == acc_id]
            
        elif "SELECT" in query_upper and "FROM DASHBOARD_CARDS" in query_upper:
            # return empty mock cards
            return []
            
        elif "SELECT ID FROM AUDIT_LOGS" in query_upper:
            action = params[0] if params else "list_dashboards"
            return [l for l in MOCK_DB_STATE["audit_logs"] if l.get("action") == action]
            
        return []

    async def execute(self, query: str, params: tuple = None):
        query_upper = query.upper()
        if "UPDATE DASHBOARDS" in query_upper:
            # params: (other_account_id, dashboard_id)
            other_account_id, dashboard_id = params
            other_account_id = uuid.UUID(other_account_id) if isinstance(other_account_id, str) else other_account_id
            dashboard_id = uuid.UUID(dashboard_id) if isinstance(dashboard_id, str) else dashboard_id
            for d in MOCK_DB_STATE["dashboards"]:
                if d["id"] == dashboard_id:
                    d["account_id"] = other_account_id
                    
        elif "INSERT INTO AUDIT_LOGS" in query_upper:
            MOCK_DB_STATE["audit_logs"].append({
                "id": uuid.uuid4(),
                "action": params[1],
                "resource": params[2],
                "created_at": datetime.datetime.now()
            })
            
        return None

from contextlib import asynccontextmanager

@asynccontextmanager
async def mock_get_db_connection():
    yield MockDbConnection()

# Globally patch the real database connection generator
import src.database.connection
src.database.connection.get_db_connection = mock_get_db_connection

import src.domains.analytics.repositories
src.domains.analytics.repositories.get_db_connection = mock_get_db_connection

import src.security.audit
src.security.audit.get_db_connection = mock_get_db_connection

async def mock_verify_tenant_isolation(request: Request):
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Not authenticated")
        
    account_id = request.headers.get("X-Account-ID", "00000000-0000-0000-0000-000000000000")
    if auth_header == "Bearer no-analytics-token":
        permissions = ["read:all"]
    else:
        permissions = ["analytics.read", "analytics.write", "read:all", "write:all"]
        
    context = get_security_context()
    new_context = context.model_copy(update={
        "user_id": "00000000-0000-0000-0000-000000000000",
        "tenant_id": uuid.UUID(account_id) if isinstance(account_id, str) else account_id,
        "organization_id": uuid.UUID(account_id) if isinstance(account_id, str) else account_id,
        "role": "admin",
        "permissions": permissions
    })
    set_security_context(new_context)
    return new_context

# Setup dependency overrides for testing
app.dependency_overrides[get_db_connection] = mock_get_db_connection
app.dependency_overrides[verify_tenant_isolation] = mock_verify_tenant_isolation

@pytest_asyncio.fixture
async def client():
    from httpx import ASGITransport
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

@pytest.fixture
def db_conn():
    return MockDbConnection()

@pytest.fixture
def test_account_id():
    return str(uuid.uuid4())

@pytest.fixture
def other_account_id():
    return str(uuid.uuid4())

@pytest.fixture
def test_user_headers(test_account_id):
    return {
        "Authorization": "Bearer mock-token",
        "X-Account-ID": test_account_id
    }

@pytest.fixture
def test_user_headers_no_analytics(test_account_id):
    return {
        "Authorization": "Bearer no-analytics-token",
        "X-Account-ID": test_account_id
    }
