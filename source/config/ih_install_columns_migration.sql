-- Migration v2: Consolidate all IH tracking into a dedicated registry table.
-- Run once against the neump schema.

-- Step 1: Create the dedicated IH asset registry table
CREATE TABLE IF NOT EXISTS neump.ih_asset_registry (
    id                    BIGSERIAL     PRIMARY KEY,
    asset_id              VARCHAR       NOT NULL,
    asset_type            VARCHAR       NOT NULL,   -- 'Agent' | 'MCP' | 'Skill'
    ih_agent_id           VARCHAR,                  -- UUID assigned by IntegrationHub API
    ih_installed_by       VARCHAR,
    ih_installed_at       TIMESTAMPTZ   DEFAULT now(),
    ih_installed_version  VARCHAR,
    is_ih_active          BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at            TIMESTAMPTZ   DEFAULT now(),
    updated_at            TIMESTAMPTZ   DEFAULT now(),
    CONSTRAINT uq_ih_asset_registry_asset_id UNIQUE (asset_id)
);

-- Step 2: Drop IH-specific columns from individual asset tables (each keeps only is_ih_registered)
ALTER TABLE neump.agent
    DROP COLUMN IF EXISTS ih_installed_by,
    DROP COLUMN IF EXISTS ih_installed_at,
    DROP COLUMN IF EXISTS ih_installed_version,
    DROP COLUMN IF EXISTS is_ih_active,
    DROP COLUMN IF EXISTS ih_agent_id;

ALTER TABLE neump.mcp
    DROP COLUMN IF EXISTS ih_installed_by,
    DROP COLUMN IF EXISTS ih_installed_at,
    DROP COLUMN IF EXISTS ih_installed_version,
    DROP COLUMN IF EXISTS is_ih_active,
    DROP COLUMN IF EXISTS ih_agent_id;

ALTER TABLE neump.skill
    DROP COLUMN IF EXISTS ih_installed_by,
    DROP COLUMN IF EXISTS ih_installed_at,
    DROP COLUMN IF EXISTS ih_installed_version,
    DROP COLUMN IF EXISTS is_ih_active,
    DROP COLUMN IF EXISTS ih_agent_id;

-- Step 3: Ensure is_ih_registered exists on each asset table (idempotent)
ALTER TABLE neump.agent  ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;
ALTER TABLE neump.mcp    ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;
ALTER TABLE neump.skill  ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;

-- Step 4: Trigger to auto-clean ih_asset_registry when an asset row is deleted
CREATE OR REPLACE FUNCTION neump.cleanup_ih_registry_on_asset_delete()
RETURNS TRIGGER AS $$
BEGIN
    DELETE FROM neump.ih_asset_registry WHERE asset_id = OLD.asset_id;
    RETURN OLD;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_cleanup_ih_registry_agent ON neump.agent;
CREATE TRIGGER trg_cleanup_ih_registry_agent
AFTER DELETE ON neump.agent
FOR EACH ROW EXECUTE FUNCTION neump.cleanup_ih_registry_on_asset_delete();

DROP TRIGGER IF EXISTS trg_cleanup_ih_registry_mcp ON neump.mcp;
CREATE TRIGGER trg_cleanup_ih_registry_mcp
AFTER DELETE ON neump.mcp
FOR EACH ROW EXECUTE FUNCTION neump.cleanup_ih_registry_on_asset_delete();

DROP TRIGGER IF EXISTS trg_cleanup_ih_registry_skill ON neump.skill;
CREATE TRIGGER trg_cleanup_ih_registry_skill
AFTER DELETE ON neump.skill
FOR EACH ROW EXECUTE FUNCTION neump.cleanup_ih_registry_on_asset_delete();
