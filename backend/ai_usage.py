"""Project-scoped AI usage recording with no prompt or credential persistence."""

from decimal import Decimal
from uuid import UUID, uuid4
from sqlalchemy import text
from .db import engine
from .identity import set_scope


def record(project_id: UUID, provider: str, model: str, agent: str, input_units: int, output_units: int, estimated_cost: Decimal | None = None):
    if min(input_units, output_units) < 0:
        raise ValueError("Usage units cannot be negative.")
    with engine.begin() as conn:
        set_scope(conn, project_id)
        conn.execute(text("""INSERT INTO ai_usage_event(project_id,id,provider,model,agent,input_units,output_units,estimated_cost)
            VALUES(:project,:id,:provider,:model,:agent,:input,:output,:cost)"""), {"project": project_id, "id": uuid4(), "provider": provider, "model": model, "agent": agent, "input": input_units, "output": output_units, "cost": estimated_cost})


def totals(project_id: UUID, agent: str | None = None):
    with engine.begin() as conn:
        set_scope(conn, project_id)
        query = "SELECT COALESCE(sum(input_units),0), COALESCE(sum(output_units),0), COALESCE(sum(estimated_cost),0) FROM ai_usage_event WHERE project_id=:project"
        params = {"project": project_id}
        if agent:
            query += " AND agent=:agent"
            params["agent"] = agent
        row = conn.execute(text(query), params).one()
        return {"input_units": row[0], "output_units": row[1], "estimated_cost": str(row[2])}
