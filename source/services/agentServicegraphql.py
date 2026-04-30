from asyncpg import Pool


async def create_agent(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            INSERT INTO neump.agent (
                asset_id,
                agent_type,
                contribution_id,
                name,
                description,
                audience,
                version,
                capabilities,
                domain_ids,
                department_id,
                repo_url,
                ecr_url,
                branch,
                agent_endpoint,
                validation_status,
                is_publish,
                is_active,
                a2a_compliant,
                mcp_compliant,
                time_saved_per_exec,
                cost_per_exec,
                est_roi,
                est_time_per_month,
                est_net_val_per_month,
                created_by,
                runtime,
                deployed,
                has_ui,
                agentasmcp,
                catalog_id, 
                catalog_data_id          
            )
            VALUES (
                $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,
                $11,$12,$13,$14,$15,$16,$17,$18,
                $19,$20,$21,$22,$23,$24,$25,$26,
                $27,$28,$29, $30, $31
            )
            RETURNING agent_id
        """,
            data.get("asset_id"),
            data["agent_type"],
            data["contribution_id"],
            data["name"],
            data.get("description"),
            data.get("audience"),
            data.get("version"),
            data.get("capabilities"),
            data.get("domain_ids"),
            data.get("department_id"),
            data.get("repo_url", ""),
            data.get("ecr_url", ""),
            data.get("branch"),
            data.get("agent_endpoint", ""),
            data.get("validation_status", "not_started"),
            data.get("is_publish", False),
            data.get("is_active", True),
            data.get("a2a_compliant", True),
            data.get("mcp_compliant", False),
            data.get("time_saved_per_exec", 0),
            data.get("cost_per_exec", 0.00),
            data.get("est_roi", 0),
            data.get("est_time_per_month", 0),
            data.get("est_net_val_per_month", 0),
            data.get("created_by"),
            data.get("runtime"),
            data.get("deployed", False),
            data.get("has_ui", False),
            data.get("agentasmcp", False),
            data.get("catalog_id"),
            data.get("catalog_data_id")
        )
