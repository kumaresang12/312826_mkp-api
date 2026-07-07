-- Migration: user_project_membership + project_ids on asset tables
-- Run once against the neump schema.

-- Drop old row-per-project design if it exists
DROP TABLE IF EXISTS neump.user_project_membership;

-- Table: one row per enterprise_id, project_ids is an array
-- Result: one user = one row with {1, 2, 3, 4, 5} instead of 5 separate rows
CREATE TABLE IF NOT EXISTS neump.user_project_membership (
    enterprise_id VARCHAR      NOT NULL PRIMARY KEY,
    project_ids   INT[]        NOT NULL DEFAULT '{}',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    updated_at    TIMESTAMPTZ  DEFAULT now()
);

-- GIN index for fast: WHERE $1 = ANY(project_ids)
CREATE INDEX IF NOT EXISTS idx_upm_project_ids
    ON neump.user_project_membership USING GIN (project_ids);

-- Add project_ids array to asset tables (same pattern as catalog_id)
ALTER TABLE neump.agent ADD COLUMN IF NOT EXISTS project_ids INT[] DEFAULT '{}';
ALTER TABLE neump.mcp   ADD COLUMN IF NOT EXISTS project_ids INT[] DEFAULT '{}';
ALTER TABLE neump.skill ADD COLUMN IF NOT EXISTS project_ids INT[] DEFAULT '{}';

-- GIN indexes for efficient array containment: WHERE $1 = ANY(project_ids)
CREATE INDEX IF NOT EXISTS idx_agent_project_ids ON neump.agent USING GIN (project_ids);
CREATE INDEX IF NOT EXISTS idx_mcp_project_ids   ON neump.mcp   USING GIN (project_ids);
CREATE INDEX IF NOT EXISTS idx_skill_project_ids ON neump.skill USING GIN (project_ids);


-- ============================================================
-- Seed data
-- ============================================================

-- Insert projects
INSERT INTO neump.project_details
    (project_name, project_description, project_owner, created_on, updated_on, created_by, updated_by, is_active, budget_allocated)
VALUES
    ('PPL Grid Operations',   'Agents for grid monitoring, SCADA, OMS, and field operations',        'vibha.pal', now(), now(), 'vibha.pal', 'vibha.pal', TRUE, 100000),
    ('PPL Customer Services', 'Agents for billing, outage notifications, and customer engagement',    'vibha.pal', now(), now(), 'vibha.pal', 'vibha.pal', TRUE, 80000),
    ('PPL Engineering',       'Agents for substation, transmission, metering, storm response',        'vibha.pal', now(), now(), 'vibha.pal', 'vibha.pal', TRUE, 120000),
    ('RIAI Demo',             'Demo environment for ReinventionAI marketplace showcase',              'vibha.pal', now(), now(), 'vibha.pal', 'vibha.pal', TRUE, 50000),
    ('Accenture SynOps',      'SynOps agents for HR, Finance, and operations automation',             'vibha.pal', now(), now(), 'vibha.pal', 'vibha.pal', TRUE, 90000)
ON CONFLICT DO NOTHING;


-- Assign user to projects as a single row with array of project_ids
-- Replace 'vibha.pal' with the actual Keycloak enterprise_id
INSERT INTO neump.user_project_membership (enterprise_id, project_ids, is_active)
SELECT
    'vibha.pal',
    ARRAY_AGG(project_id ORDER BY project_id),
    TRUE
FROM neump.project_details
WHERE project_name IN ('PPL Grid Operations', 'PPL Customer Services', 'PPL Engineering', 'RIAI Demo', 'Accenture SynOps')
  AND is_active = TRUE
ON CONFLICT (enterprise_id)
DO UPDATE SET
    project_ids = EXCLUDED.project_ids,
    updated_at  = now();


-- Verify: should show 1 row with array of project_ids
SELECT
    upm.enterprise_id,
    upm.project_ids,
    upm.is_active,
    upm.updated_at,
    ARRAY(
        SELECT project_name FROM neump.project_details
        WHERE project_id = ANY(upm.project_ids)
        ORDER BY project_id
    ) AS project_names
FROM neump.user_project_membership upm;
