from typing import List, Dict, Any, Optional


async def get_tenant_by_code(pool, tenant_code: str) -> Optional[Dict[str, Any]]:
    """
    Fetch tenant by tenant code.

    Args:
        pool: Database connection pool
        tenant_code: Tenant code to lookup

    Returns:
        Dictionary with tenant data or None if not found
    """
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT 
                id,
                code,
                name,
                description,
                max_depth,
                status,
                created_by,
                updated_by,
                created_at,
                updated_at
            FROM hierarchy_app.tenant
            WHERE code = $1
            """,
            tenant_code,
        )

    if not row:
        return None

    return {
        "id": row["id"],
        "code": row["code"],
        "name": row["name"],
        "description": row["description"],
        "max_depth": row["max_depth"],
        "status": row["status"],
        "created_by": row["created_by"],
        "created_at": str(row["created_at"]) if row["created_at"] else None,
        "updated_at": str(row["updated_at"]) if row["updated_at"] else None,
    }


async def get_all_tenants(pool, status: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Fetch all tenants, optionally filtered by status.

    Args:
        pool: Database connection pool
        status: Optional status filter ('active' or 'archived')

    Returns:
        List of tenant dictionaries
    """
    async with pool.acquire() as conn:
        if status:
            rows = await conn.fetch(
                """
                SELECT 
                    id,
                    code,
                    name,
                    description,
                    max_depth,
                    status,
                    created_by,
                    created_at,
                    updated_at
                FROM hierarchy_app.tenant
                WHERE status = $1
                ORDER BY created_at DESC
                """,
                status,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT 
                    id,
                    code,
                    name,
                    description,
                    max_depth,
                    status,
                    created_by,
                    created_at,
                    updated_at
                FROM hierarchy_app.tenant
                ORDER BY created_at DESC
                """
            )

    return [
        {
            "id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "description": row["description"],
            "max_depth": row["max_depth"],
            "status": row["status"],
            "created_by": row["created_by"],
            "created_at": str(row["created_at"]) if row["created_at"] else None,
            "updated_at": str(row["updated_at"]) if row["updated_at"] else None,
        }
        for row in rows
    ]


async def get_active_nodes_by_tenant(pool, tenant_id: int) -> List[Dict[str, Any]]:
    """
    Fetch all active nodes for a tenant, ordered for tree building.
    Filters by is_active = TRUE AND is_enabled = TRUE.

    Args:
        pool: Database connection pool
        tenant_id: Tenant ID

    Returns:
        List of node dictionaries ordered by depth, parent_id, sort_order, id
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT 
                id,
                parent_id,
                name,
                slug,
                description,
                depth,
                sort_order,
                status,
                metadata,
                is_active,
                is_enabled,
                icon,
                created_by,
                created_at,
                updated_at,
                archived_at
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1
              AND status = 'active'
              AND is_active = TRUE
              AND is_enabled = TRUE
            ORDER BY depth, parent_id NULLS FIRST, sort_order, id
            """,
            tenant_id,
        )

    return [
        {
            "id": row["id"],
            "parent_id": row["parent_id"],
            "name": row["name"],
            "slug": row["slug"],
            "description": row["description"],
            "depth": row["depth"],
            "sort_order": row["sort_order"],
            "status": row["status"],
            "metadata": row["metadata"],
            "is_active": row["is_active"],
            "is_enabled": row["is_enabled"],
            "icon": row["icon"],
            "created_by": row["created_by"],
            "created_at": str(row["created_at"]) if row["created_at"] else None,
            "updated_at": str(row["updated_at"]) if row["updated_at"] else None,
            "archived_at": str(row["archived_at"]) if row["archived_at"] else None,
        }
        for row in rows
    ]


async def get_active_nodes_by_tenant_for_settings(pool, tenant_id: int) -> List[Dict[str, Any]]:
    """
    Fetch all active nodes for a tenant (for settings view), ordered for tree building.
    Filters by is_active = TRUE only (not is_enabled).

    Args:
        pool: Database connection pool
        tenant_id: Tenant ID

    Returns:
        List of node dictionaries ordered by depth, parent_id, sort_order, id
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT 
                id,
                parent_id,
                name,
                slug,
                description,
                depth,
                sort_order,
                status,
                metadata,
                is_active,
                is_enabled,
                icon,
                created_by,
                created_at,
                updated_at,
                archived_at
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1
              AND status = 'active'
              AND is_active = TRUE
            ORDER BY depth, parent_id NULLS FIRST, sort_order, id
            """,
            tenant_id,
        )

    return [
        {
            "id": row["id"],
            "parent_id": row["parent_id"],
            "name": row["name"],
            "slug": row["slug"],
            "description": row["description"],
            "depth": row["depth"],
            "sort_order": row["sort_order"],
            "status": row["status"],
            "metadata": row["metadata"],
            "is_active": row["is_active"],
            "is_enabled": row["is_enabled"],
            "icon": row["icon"],
            "created_by": row["created_by"],
            "created_at": str(row["created_at"]) if row["created_at"] else None,
            "updated_at": str(row["updated_at"]) if row["updated_at"] else None,
            "archived_at": str(row["archived_at"]) if row["archived_at"] else None,
        }
        for row in rows
    ]


async def get_active_attachments_by_tenant(pool, tenant_id: int) -> List[Dict[str, Any]]:
    """
    Fetch all active attachments for a tenant's nodes.

    Args:
        pool: Database connection pool
        tenant_id: Tenant ID

    Returns:
        List of attachment dictionaries grouped by node_id
    """
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT 
                id,
                node_id,
                owner_service,
                entity_type,
                entity_id,
                relation_metadata,
                attached_by,
                attached_at
            FROM hierarchy_app.attached_entity
            WHERE tenant_id = $1
              AND detached_at IS NULL
            ORDER BY node_id, id
            """,
            tenant_id,
        )

    return [
        {
            "id": row["id"],
            "node_id": row["node_id"],
            "owner_service": row["owner_service"],
            "entity_type": row["entity_type"],
            "entity_id": row["entity_id"],
            "relation_metadata": row["relation_metadata"],
            "attached_by": row["attached_by"],
            "attached_at": str(row["attached_at"]) if row["attached_at"] else None,
        }
        for row in rows
    ]


def build_tree_structure(
    nodes: List[Dict[str, Any]],
    attachments: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, Any]]:
    """
    Build hierarchical tree structure from flat node list.

    Args:
        nodes: List of node dictionaries
        attachments: Optional list of attachment dictionaries

    Returns:
        List of root nodes with nested children
    """
    # Create a map of node_id -> node for quick lookup
    node_map = {}
    roots = []

    # Group attachments by node_id if provided
    attachments_by_node = {}
    if attachments:
        for attachment in attachments:
            node_id = attachment["node_id"]
            if node_id not in attachments_by_node:
                attachments_by_node[node_id] = []
            # Remove node_id from attachment as it's redundant
            attachment_copy = {k: v for k, v in attachment.items() if k != "node_id"}
            attachments_by_node[node_id].append(attachment_copy)

    # Initialize each node with empty children array
    for node in nodes:
        node_copy = node.copy()
        node_copy["associated_children"] = []  # Initialize empty list for all descendants
        node_copy["children"] = []

        # Add attachments if they exist and were requested
        if attachments is not None:
            node_copy["attached_entities"] = attachments_by_node.get(node["id"], [])

        node_map[node["id"]] = node_copy

    # Build the tree by connecting children to parents
    for node in nodes:
        node_obj = node_map[node["id"]]
        parent_id = node["parent_id"]

        if parent_id is None:
            # This is a root node
            roots.append(node_obj)
        else:
            # This is a child node - add to parent's children
            parent_node = node_map.get(parent_id)
            if parent_node:
                parent_node["children"].append(node_obj)

    # Helper function to collect all descendant IDs recursively
    def collect_all_descendants(node: Dict[str, Any]) -> List[int]:
        """
        Recursively collect all descendant node IDs.

        Args:
            node: The node to collect descendants from

        Returns:
            List of all descendant node IDs (children, grandchildren, etc.)
        """
        descendant_ids = []

        for child in node.get("children", []):
            # Add the child's ID
            descendant_ids.append(child["id"])

            # Recursively add all of the child's descendants
            descendant_ids.extend(collect_all_descendants(child))

        return descendant_ids

    # Populate associated_children for all nodes
    for node in node_map.values():
        node["associated_children"] = collect_all_descendants(node)

    return roots


async def get_tenant_tree(
    pool,
    tenant_code: str,
    include_entities: bool = False
) -> Dict[str, Any]:
    """
    Get complete tenant hierarchy tree.

    Args:
        pool: Database connection pool
        tenant_code: Tenant code to lookup
        include_entities: Whether to include attached entities

    Returns:
        Dictionary with tenant info and tree roots
    """
    # Get tenant
    tenant = await get_tenant_by_code(pool, tenant_code)

    if not tenant:
        return {
            "tenant": None,
            "roots": [],
            "error": "TENANT_NOT_FOUND"
        }

    # Get all active nodes for the tenant
    nodes = await get_active_nodes_by_tenant(pool, tenant["id"])

    # Get attachments if requested
    attachments = None
    if include_entities:
        attachments = await get_active_attachments_by_tenant(pool, tenant["id"])

    # Build tree structure
    roots = build_tree_structure(nodes, attachments)

    return {
        "tenant": tenant,
        "roots": roots
    }


async def get_tenant_tree_setting(
    pool,
    tenant_code: str,
    include_entities: bool = False
) -> Dict[str, Any]:
    """
    Get complete tenant hierarchy tree for settings view.
    Filters by is_active = TRUE only (not is_enabled).

    Args:
        pool: Database connection pool
        tenant_code: Tenant code to lookup
        include_entities: Whether to include attached entities

    Returns:
        Dictionary with tenant info and tree roots
    """
    # Get tenant
    tenant = await get_tenant_by_code(pool, tenant_code)

    if not tenant:
        return {
            "tenant": None,
            "roots": [],
            "error": "TENANT_NOT_FOUND"
        }

    # Get all active nodes for the tenant (settings view - only is_active filter)
    nodes = await get_active_nodes_by_tenant_for_settings(pool, tenant["id"])

    # Get attachments if requested
    attachments = None
    if include_entities:
        attachments = await get_active_attachments_by_tenant(pool, tenant["id"])

    # Build tree structure
    roots = build_tree_structure(nodes, attachments)

    return {
        "tenant": tenant,
        "roots": roots
    }


async def get_node_by_id(pool, tenant_code: str, node_id: int) -> Dict[str, Any]:
    """
    Get a single hierarchy node by ID.

    Args:
        pool: Database connection pool
        tenant_code: Tenant code
        node_id: Node ID to retrieve

    Returns:
        Dictionary with node data or error information
    """
    async with pool.acquire() as conn:
        # Get tenant
        tenant = await conn.fetchrow(
            "SELECT id FROM hierarchy_app.tenant WHERE code = $1",
            tenant_code
        )

        if not tenant:
            return {
                "error": "TENANT_NOT_FOUND",
                "message": f"Tenant with code '{tenant_code}' not found"
            }

        tenant_id = tenant["id"]

        # Get node
        row = await conn.fetchrow(
            """
            SELECT 
                id,
                parent_id,
                name,
                slug,
                description,
                depth,
                sort_order,
                status,
                metadata,
                is_active,
                is_enabled,
                icon,
                created_by,
                created_at,
                updated_at,
                archived_at
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1 AND id = $2
            """,
            tenant_id, node_id
        )

        if not row:
            return {
                "error": "NODE_NOT_FOUND",
                "message": f"Node {node_id} not found in tenant '{tenant_code}'"
            }

        return {
            "node": {
                "id": row["id"],
                "parent_id": row["parent_id"],
                "name": row["name"],
                "slug": row["slug"],
                "description": row["description"],
                "depth": row["depth"],
                "sort_order": row["sort_order"],
                "status": row["status"],
                "metadata": row["metadata"],
                "is_active": row["is_active"],
                "is_enabled": row["is_enabled"],
                "icon": row["icon"],
                "created_by": row["created_by"],
                "created_at": str(row["created_at"]) if row["created_at"] else None,
                "updated_at": str(row["updated_at"]) if row["updated_at"] else None,
                "archived_at": str(row["archived_at"]) if row["archived_at"] else None,
            }
        }


async def get_node_children(pool, tenant_code: str, node_id: int, include_entities: bool = False) -> Dict[str, Any]:
    """
    Get direct children of a hierarchy node.

    Args:
        pool: Database connection pool
        tenant_code: Tenant code
        node_id: Parent node ID
        include_entities: Whether to include attached entities for children

    Returns:
        Dictionary with node and its children or error information
    """
    async with pool.acquire() as conn:
        # Get tenant
        tenant = await conn.fetchrow(
            "SELECT id FROM hierarchy_app.tenant WHERE code = $1",
            tenant_code
        )

        if not tenant:
            return {
                "error": "TENANT_NOT_FOUND",
                "message": f"Tenant with code '{tenant_code}' not found"
            }

        tenant_id = tenant["id"]

        # Get parent node
        parent_row = await conn.fetchrow(
            """
            SELECT 
                id, parent_id, name, slug, description, depth, sort_order,
                status, metadata, is_active, is_enabled, icon, created_by, created_at, updated_at, archived_at
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1 AND id = $2
            """,
            tenant_id, node_id
        )

        if not parent_row:
            return {
                "error": "NODE_NOT_FOUND",
                "message": f"Node {node_id} not found in tenant '{tenant_code}'"
            }

        # Get direct children
        children_rows = await conn.fetch(
            """
            SELECT 
                id, parent_id, name, slug, description, depth, sort_order,
                status, metadata, is_active, is_enabled, icon, created_by, created_at, updated_at, archived_at
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1 AND parent_id = $2
            ORDER BY sort_order, id
            """,
            tenant_id, node_id
        )

        children = []
        for row in children_rows:
            child = {
                "id": row["id"],
                "parent_id": row["parent_id"],
                "name": row["name"],
                "slug": row["slug"],
                "description": row["description"],
                "depth": row["depth"],
                "sort_order": row["sort_order"],
                "status": row["status"],
                "metadata": row["metadata"],
                "is_active": row["is_active"],
                "is_enabled": row["is_enabled"],
                "icon": row["icon"],
                "created_by": row["created_by"],
                "created_at": str(row["created_at"]) if row["created_at"] else None,
                "updated_at": str(row["updated_at"]) if row["updated_at"] else None,
                "archived_at": str(row["archived_at"]) if row["archived_at"] else None,
                "children": []
            }

            # Add entities if requested
            if include_entities:
                entity_rows = await conn.fetch(
                    """
                    SELECT 
                        id, owner_service, entity_type, entity_id,
                        relation_metadata, attached_by, attached_at
                    FROM hierarchy_app.attached_entity
                    WHERE tenant_id = $1 AND node_id = $2 AND detached_at IS NULL
                    ORDER BY id
                    """,
                    tenant_id, row["id"]
                )

                child["attached_entities"] = [
                    {
                        "id": e["id"],
                        "owner_service": e["owner_service"],
                        "entity_type": e["entity_type"],
                        "entity_id": e["entity_id"],
                        "relation_metadata": e["relation_metadata"],
                        "attached_by": e["attached_by"],
                        "attached_at": str(e["attached_at"]) if e["attached_at"] else None,
                    }
                    for e in entity_rows
                ]

            children.append(child)

        return {
            "node": {
                "id": parent_row["id"],
                "parent_id": parent_row["parent_id"],
                "name": parent_row["name"],
                "slug": parent_row["slug"],
                "description": parent_row["description"],
                "depth": parent_row["depth"],
                "sort_order": parent_row["sort_order"],
                "status": parent_row["status"],
                "metadata": parent_row["metadata"],
                "is_active": parent_row["is_active"],
                "is_enabled": parent_row["is_enabled"],
                "icon": parent_row["icon"],
                "created_by": parent_row["created_by"],
                "created_at": str(parent_row["created_at"]) if parent_row["created_at"] else None,
                "updated_at": str(parent_row["updated_at"]) if parent_row["updated_at"] else None,
                "archived_at": str(parent_row["archived_at"]) if parent_row["archived_at"] else None,
            },
            "children": children
        }


async def get_node_attached_entities(pool, tenant_code: str, node_id: int) -> Dict[str, Any]:
    """
    Get all active attached entities for a hierarchy node.

    Args:
        pool: Database connection pool
        tenant_code: Tenant code
        node_id: Node ID

    Returns:
        Dictionary with node and its attached entities or error information
    """
    async with pool.acquire() as conn:
        # Get tenant
        tenant = await conn.fetchrow(
            "SELECT id FROM hierarchy_app.tenant WHERE code = $1",
            tenant_code
        )

        if not tenant:
            return {
                "error": "TENANT_NOT_FOUND",
                "message": f"Tenant with code '{tenant_code}' not found"
            }

        tenant_id = tenant["id"]

        # Get node
        node_row = await conn.fetchrow(
            """
            SELECT 
                id, parent_id, name, slug, description, depth, sort_order,
                status, metadata, is_active, is_enabled, icon, created_by, created_at, updated_at, archived_at
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1 AND id = $2
            """,
            tenant_id, node_id
        )

        if not node_row:
            return {
                "error": "NODE_NOT_FOUND",
                "message": f"Node {node_id} not found in tenant '{tenant_code}'"
            }

        # Get attached entities
        entity_rows = await conn.fetch(
            """
            SELECT 
                id, owner_service, entity_type, entity_id,
                relation_metadata, attached_by, attached_at
            FROM hierarchy_app.attached_entity
            WHERE tenant_id = $1 AND node_id = $2 AND detached_at IS NULL
            ORDER BY id
            """,
            tenant_id, node_id
        )

        attached_entities = [
            {
                "id": row["id"],
                "owner_service": row["owner_service"],
                "entity_type": row["entity_type"],
                "entity_id": row["entity_id"],
                "relation_metadata": row["relation_metadata"],
                "attached_by": row["attached_by"],
                "attached_at": str(row["attached_at"]) if row["attached_at"] else None,
            }
            for row in entity_rows
        ]

        return {
            "node": {
                "id": node_row["id"],
                "parent_id": node_row["parent_id"],
                "name": node_row["name"],
                "slug": node_row["slug"],
                "description": node_row["description"],
                "depth": node_row["depth"],
                "sort_order": node_row["sort_order"],
                "status": node_row["status"],
                "metadata": node_row["metadata"],
                "is_active": node_row["is_active"],
                "is_enabled": node_row["is_enabled"],
                "icon": node_row["icon"],
                "created_by": node_row["created_by"],
                "created_at": str(node_row["created_at"]) if node_row["created_at"] else None,
                "updated_at": str(node_row["updated_at"]) if node_row["updated_at"] else None,
                "archived_at": str(node_row["archived_at"]) if node_row["archived_at"] else None,
            },
            "attached_entities": attached_entities
        }


async def enable_tree_node(pool, tenant_id: int, node_id: int, updated_by: str = None) -> Dict[str, Any]:
    """
    Enable a specific node by setting is_enabled to TRUE.
    Only the specified node is enabled, not its descendants.

    Args:
        pool: Database connection pool
        tenant_id: Tenant ID
        node_id: Node ID to enable
        updated_by: User who is performing the update

    Returns:
        Dictionary with enabled node ID or error dictionary
    """
    async with pool.acquire() as conn:
        # Check if node exists
        node_check = await conn.fetchrow(
            """
            SELECT id, is_enabled 
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1 AND id = $2 AND status = 'active'
            """,
            tenant_id, node_id
        )

        if not node_check:
            return {
                "error": "NODE_NOT_FOUND",
                "message": f"Node {node_id} not found or not active in tenant {tenant_id}"
            }

        # Update the node
        row = await conn.fetchrow(
            """
            UPDATE hierarchy_app.hierarchy_node
            SET is_enabled = TRUE,
                updated_by = $3,
                updated_at = NOW()
            WHERE tenant_id = $1 AND id = $2
            RETURNING id
            """,
            tenant_id, node_id, updated_by
        )

        if not row:
            return {
                "error": "UPDATE_FAILED",
                "message": "Failed to enable node"
            }

        return {
            "enabled_node_id": row["id"]
        }


async def disable_tree_node(pool, tenant_id: int, node_id: int, updated_by: str = None) -> Dict[str, Any]:
    """
    Disable a specific node and all its descendants by setting is_enabled to FALSE.

    Args:
        pool: Database connection pool
        tenant_id: Tenant ID
        node_id: Node ID to disable (along with all its children)
        updated_by: User who is performing the update

    Returns:
        Dictionary with updated node and count of disabled descendants, or error dictionary
    """
    async with pool.acquire() as conn:
        # Check if node exists
        node_check = await conn.fetchrow(
            """
            SELECT id, is_enabled 
            FROM hierarchy_app.hierarchy_node
            WHERE tenant_id = $1 AND id = $2 AND status = 'active'
            """,
            tenant_id, node_id
        )

        if not node_check:
            return {
                "error": "NODE_NOT_FOUND",
                "message": f"Node {node_id} not found or not active in tenant {tenant_id}"
            }

        # Get all descendant IDs using recursive CTE
        descendant_rows = await conn.fetch(
            """
            WITH RECURSIVE descendants AS (
                SELECT id, parent_id, name
                FROM hierarchy_app.hierarchy_node
                WHERE tenant_id = $1 AND parent_id = $2 AND status = 'active'

                UNION ALL

                SELECT n.id, n.parent_id, n.name
                FROM hierarchy_app.hierarchy_node n
                INNER JOIN descendants d ON n.parent_id = d.id
                WHERE n.tenant_id = $1 AND n.status = 'active'
            )
            SELECT id FROM descendants
            """,
            tenant_id, node_id
        )

        descendant_ids = [row["id"] for row in descendant_rows]

        # Update the specified node
        updated_node = await conn.fetchrow(
            """
            UPDATE hierarchy_app.hierarchy_node
            SET is_enabled = FALSE,
                updated_by = $3,
                updated_at = NOW()
            WHERE tenant_id = $1 AND id = $2
            RETURNING id, tenant_id, parent_id, name, slug, description, depth,
                      sort_order, status, metadata, is_active, is_enabled, 
                      created_by, updated_by, created_at, updated_at, archived_at
            """,
            tenant_id, node_id, updated_by
        )

        if not updated_node:
            return {
                "error": "UPDATE_FAILED",
                "message": "Failed to disable node"
            }

        # Update all descendants if any exist
        children_updated_count = 0
        if descendant_ids:
            children_updated_count = await conn.execute(
                """
                UPDATE hierarchy_app.hierarchy_node
                SET is_enabled = FALSE,
                    updated_by = $3,
                    updated_at = NOW()
                WHERE tenant_id = $1 AND id = ANY($2::int[])
                """,
                tenant_id, descendant_ids, updated_by
            )
            # Extract the count from the result string "UPDATE N"
            if children_updated_count:
                children_updated_count = int(children_updated_count.split()[-1])

        # Build list of all disabled node IDs (main node + descendants)
        all_disabled_ids = [node_id] + descendant_ids

        return {
            "disabled_node_ids": all_disabled_ids,
            "descendants_disabled_count": children_updated_count
        }

