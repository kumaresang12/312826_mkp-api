-- Migration v2: Consolidate all IH tracking into a dedicated registry table.
-- Run once against the neump schema.

-- Step 1: Create the dedicated IH asset registry table
-- No UNIQUE constraint on asset_id — multiple history rows per asset are intentional
-- (install → delete → reinstall each produce a separate row).
CREATE TABLE IF NOT EXISTS neump.ih_asset_registry (
    id                    BIGSERIAL     PRIMARY KEY,
    asset_id              VARCHAR       NOT NULL,
    asset_type            VARCHAR       NOT NULL,
    ih_installed_by       VARCHAR,
    ih_installed_at       TIMESTAMPTZ   DEFAULT now(),
    ih_installed_version  VARCHAR,
    is_ih_active          BOOLEAN       NOT NULL DEFAULT TRUE,
    uninstalled_at        TIMESTAMPTZ   DEFAULT NULL,
    uninstalled_by        VARCHAR       DEFAULT NULL,
    contribution_id       VARCHAR       DEFAULT NULL
);

-- Step 1b: Drop the old single-row-per-asset unique constraint if it exists
-- (allows multiple history rows per asset going forward)
ALTER TABLE neump.ih_asset_registry DROP CONSTRAINT IF EXISTS uq_ih_asset_registry_asset_id;

-- Ensure uninstalled_at / uninstalled_by columns exist for existing installations
ALTER TABLE neump.ih_asset_registry ADD COLUMN IF NOT EXISTS uninstalled_at    TIMESTAMPTZ DEFAULT NULL;
ALTER TABLE neump.ih_asset_registry ADD COLUMN IF NOT EXISTS uninstalled_by    VARCHAR       DEFAULT NULL;
ALTER TABLE neump.ih_asset_registry ADD COLUMN IF NOT EXISTS contribution_id   VARCHAR       DEFAULT NULL;


-- Step 3: Ensure is_ih_registered exists on each asset table (idempotent)
ALTER TABLE neump.agent  ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;
ALTER TABLE neump.mcp    ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;
ALTER TABLE neump.skill  ADD COLUMN IF NOT EXISTS is_ih_registered BOOLEAN DEFAULT FALSE;

DROP TRIGGER IF EXISTS trg_sync_is_ih_registered ON neump.ih_asset_registry;
DROP FUNCTION IF EXISTS neump.sync_is_ih_registered_on_registry_deactivate();


