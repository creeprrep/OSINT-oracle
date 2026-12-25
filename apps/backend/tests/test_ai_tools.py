from uuid import uuid4

import pytest

from oracle_app.ai.tools import ToolError, ToolRegistry


async def test_registry_restricts_names_and_arguments():
    registry = ToolRegistry()
    case_id = uuid4()

    async def read_case(requested_case, _session):
        return {"case": str(requested_case)}

    registry.register("case_context", read_case)
    assert await registry.execute("case_context", {}, case_id, None) == {"case": str(case_id)}
    with pytest.raises(ToolError):
        await registry.execute("delete_case", {}, case_id, None)
    with pytest.raises(ToolError):
        await registry.execute("case_context", {"case_id": str(uuid4())}, case_id, None)
    with pytest.raises(ValueError):
        registry.register("case_context", read_case)
