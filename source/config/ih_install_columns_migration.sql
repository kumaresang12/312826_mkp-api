-- Migration v2: Consolidate all IH tracking into a dedicated registry table.
-- Run once against the neump schema.

-- Step 1: Create the dedicated IH asset registry table
CREATE TABLE IF NOT EXISTS neump.ih_asset_registry (
    id                    BIGSERIAL     PRIMARY KEY,
    asset_id              VARCHAR       NOT NULL,
    asset_type            VARCHAR       NOT NULL,   -- 'Agent' | 'MCP' | 'Skill'
    ih_installed_by       VARCHAR,
    ih_installed_at       TIMESTAMPTZ   DEFAULT now(),
    ih_installed_version  VARCHAR,
    is_ih_active          BOOLEAN       NOT NULL DEFAULT TRUE,
    uninstalled_at        TIMESTAMPTZ   DEFAULT NULL,
    uninstalled_by        VARCHAR       DEFAULT NULL,
    CONSTRAINT uq_ih_asset_registry_asset_id UNIQUE (asset_id)
);

-- Ensure uninstalled_at / uninstalled_by columns exist for existing installations
ALTER TABLE neump.ih_asset_registry ADD COLUMN IF NOT EXISTS uninstalled_at TIMESTAMPTZ DEFAULT NULL;
ALTER TABLE neump.ih_asset_registry ADD COLUMN IF NOT EXISTS uninstalled_by VARCHAR       DEFAULT NULL;


-- Step 3: Ensure is_ih_registered exists on each asset table (idempotent)
ALTER TABLE neump.agent  ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;
ALTER TABLE neump.mcp    ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;
ALTER TABLE neump.skill  ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;

-- Step 4: Trigger on ih_asset_registry — when soft-deleted (is_ih_active -> FALSE),
--         propagate is_ih_registered = FALSE back to the source asset table.
CREATE OR REPLACE FUNCTION neump.sync_is_ih_registered_on_registry_deactivate()
RETURNS TRIGGER AS $$
BEGIN
    -- Only act when is_ih_active transitions from TRUE to FALSE
    IF OLD.is_ih_active = TRUE AND NEW.is_ih_active = FALSE THEN
        IF NEW.asset_type = 'Agent' THEN
            UPDATE neump.agent  SET is_ih_registered = FALSE WHERE asset_id = NEW.asset_id;
        ELSIF NEW.asset_type = 'MCP' THEN
            UPDATE neump.mcp    SET is_ih_registered = FALSE WHERE asset_id = NEW.asset_id;
        ELSIF NEW.asset_type = 'Skill' THEN
            UPDATE neump.skill  SET is_ih_registered = FALSE WHERE asset_id = NEW.asset_id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_sync_is_ih_registered ON neump.ih_asset_registry;
CREATE TRIGGER trg_sync_is_ih_registered
AFTER UPDATE OF is_ih_active ON neump.ih_asset_registry
FOR EACH ROW EXECUTE FUNCTION neump.sync_is_ih_registered_on_registry_deactivate();


