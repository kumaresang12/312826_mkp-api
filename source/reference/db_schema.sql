-- =========================================================
-- NEUMP Skill Contribution - PostgreSQL Setup Script
-- Includes:
-- 1) skill table
-- 2) indexes
-- 3) name uniqueness guard
-- 4) asset_id + last_updated trigger
-- 5) validation status sync trigger
-- 6) sample insert
-- =========================================================

-- Required for uuid_generate_v4()
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =========================
-- SKILL TABLE
-- =========================
CREATE TABLE IF NOT EXISTS neump.skill (
    id INTEGER GENERATED ALWAYS AS IDENTITY,
    contribution_id UUID NOT NULL DEFAULT uuid_generate_v4(),
    asset_id VARCHAR(100) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,

    -- aligned with agent/mcp contribution type
    type VARCHAR(50) NOT NULL
        CHECK (type IN ('packaged', 'deployed', 'source_code')),

    version VARCHAR(20) NOT NULL,
    publisher VARCHAR(100),
    license VARCHAR(100),

    -- minimal skill flags
    executable BOOLEAN DEFAULT TRUE,

    -- platform classification
    domain INTEGER[],
    department INTEGER,
    capabilities TEXT[],
    integrations TEXT[],

    -- lifecycle/governance (aligned with existing tables)
    published BOOLEAN DEFAULT FALSE,
    active BOOLEAN DEFAULT TRUE,
    status VARCHAR(50) DEFAULT 'draft',
    repo_url VARCHAR(500),
    branch VARCHAR(255),
    merge_ref VARCHAR(255),
    catalog INTEGER[],
    catalog_data INTEGER[],
    runtime VARCHAR(100),
    deployed BOOLEAN DEFAULT FALSE,

    usage JSONB DEFAULT '{"rating":"4.8","total_runs":"10"}'::jsonb,

    created_by VARCHAR(100),
    updated_by VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_updated TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT skill_pkey PRIMARY KEY (id),
    CONSTRAINT skill_asset_id_key UNIQUE (asset_id),
    CONSTRAINT fk_skill_department FOREIGN KEY (department)
        REFERENCES neump.department (department_id)
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
);

-- =========================
-- INDEXES
-- =========================
CREATE INDEX IF NOT EXISTS idx_skill_status
    ON neump.skill(status);

CREATE INDEX IF NOT EXISTS idx_skill_published_active
    ON neump.skill(published, active);

-- Case-insensitive, trimmed uniqueness for name
CREATE UNIQUE INDEX IF NOT EXISTS ux_skill_name_ci
    ON neump.skill (lower(btrim(name)));

-- =========================
-- TRIGGER FUNCTION: NAME GUARD
-- =========================
CREATE OR REPLACE FUNCTION neump.skill_name_guard()
RETURNS TRIGGER AS $$
BEGIN
    NEW.name := btrim(NEW.name);

    IF NEW.name = '' THEN
        RAISE EXCEPTION 'Skill name cannot be empty';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM neump.skill s
        WHERE lower(btrim(s.name)) = lower(NEW.name)
          AND s.id IS DISTINCT FROM NEW.id
    ) THEN
        RAISE EXCEPTION 'Skill name "%" already exists. Please choose a different name.', NEW.name
            USING ERRCODE = '23505';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_skill_name_guard ON neump.skill;

CREATE TRIGGER trg_skill_name_guard
BEFORE INSERT OR UPDATE OF name
ON neump.skill
FOR EACH ROW
EXECUTE FUNCTION neump.skill_name_guard();

-- =========================
-- TRIGGER FUNCTION: ASSET ID + LAST UPDATED
-- =========================
CREATE OR REPLACE FUNCTION neump.skill_id_guard()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.asset_id := 'skill_' || NEW.id;
        RETURN NEW;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF OLD.asset_id IS NOT NULL AND NEW.asset_id <> OLD.asset_id THEN
            RAISE EXCEPTION 'asset_id cannot be updated';
        END IF;

        NEW.last_updated := now();
        RETURN NEW;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_skill_asset_insert ON neump.skill;
CREATE TRIGGER trg_skill_asset_insert
BEFORE INSERT ON neump.skill
FOR EACH ROW
EXECUTE FUNCTION neump.skill_id_guard();

DROP TRIGGER IF EXISTS trg_skill_asset_update ON neump.skill;
CREATE TRIGGER trg_skill_asset_update
BEFORE UPDATE ON neump.skill
FOR EACH ROW
EXECUTE FUNCTION neump.skill_id_guard();

-- Skill status lifecycle is handled by skill contribution APIs.

