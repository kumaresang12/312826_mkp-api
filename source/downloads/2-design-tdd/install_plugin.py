"""
2-design-tdd Plugin — One-Click Installer

Usage:
    python install_plugin.py          (install for current user)
    python install_plugin.py --help   (show help)

What this script does:
  1. Copies the 2-design-tdd plugin to ~/.claude/plugins/2-design-tdd/
  2. Creates slash commands in ~/.claude/commands/ so Claude Code discovers them
  3. Cleans up any legacy tdd-gen entries
  4. Verifies the installation

After running, just start Claude Code normally — no special flags needed.
"""

import json
import os
import platform
import shutil
import sys
from pathlib import Path


# ── Configuration ────────────────────────────────────────────────────────────

PLUGIN_NAME = "2-design-tdd"
PLUGIN_VERSION = "2.0.0"

# Map of skill directory names → slash command names (all 5 skills)
SKILL_COMMANDS = {
    "setup":           "2-design-tdd-setup",
    "check-prereqs":   "2-design-tdd-check-prereqs",
    "generate":        "2-design-tdd-generate",
    "convert-to-word": "2-design-tdd-convert-to-word",
    "setup-ralph":     "2-design-tdd-setup-ralph",
}

# Skills that accept user arguments
SKILLS_WITH_ARGS = {
    "generate", "convert-to-word", "setup-ralph",
}


# ── Helpers ──────────────────────────────────────────────────────────────────

def print_banner():
    print(r"""
  ╔══════════════════════════════════════════════════════════╗
  ║                                                          ║
  ║   2-design-tdd Plugin Installer  (v2.0.0)               ║
  ║   ───────────────────────────────────────                ║
  ║   Installs the TDD generation pipeline plugin            ║
  ║   for Claude Code (SDLC Phase 2 — Design).              ║
  ║                                                          ║
  ╚══════════════════════════════════════════════════════════╝
    """)


def print_step(num, total, text):
    print(f"\n  [{num}/{total}] {text}")
    print(f"  {'─' * 50}")


def print_ok(text):
    print(f"    + {text}")


def print_warn(text):
    print(f"    ~ {text}")


def print_fail(text):
    print(f"    X {text}")


def ask_yes_no(prompt, default=True):
    suffix = " [Y/n]: " if default else " [y/N]: "
    answer = input(f"    {prompt}{suffix}").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def safe_read_json(path):
    """Read a JSON file, return empty dict if missing or invalid."""
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def safe_write_json(path, data):
    """Write JSON with nice formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ── Core Logic ───────────────────────────────────────────────────────────────

def get_claude_home():
    """Get the ~/.claude directory path."""
    return Path.home() / ".claude"


def get_plugin_source():
    """Get the source plugin directory (same folder as this script)."""
    return Path(__file__).resolve().parent


def step1_copy_plugin(source, dest):
    """Copy the plugin files to ~/.claude/plugins/2-design-tdd/."""
    print_step(1, 4, "Copying plugin files")

    if dest.exists():
        print_warn(f"Plugin already exists at: {dest}")
        if not ask_yes_no("Overwrite with this version?"):
            print_ok("Keeping existing installation.")
            return True
        shutil.rmtree(dest)

    # Files and directories to copy (skip installer artifacts and docs)
    skip = {
        "install_plugin.py",
        "install_plugin.bat",
        "uninstall_plugin.py",
        "uninstall_plugin.bat",
        "INSTALL_INSTRUCTIONS.md",
        "INSTALLATION.md",
    }

    dest.mkdir(parents=True, exist_ok=True)

    for item in source.iterdir():
        if item.name in skip:
            continue
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)

    # Verify critical file exists
    manifest = dest / ".claude-plugin" / "plugin.json"
    if not manifest.exists():
        print_fail("plugin.json not found after copy — installation may be corrupt.")
        return False

    file_count = sum(1 for _ in dest.rglob("*") if _.is_file())
    print_ok(f"Copied {file_count} files to: {dest}")
    return True


def step2_create_commands(source, commands_dir, plugin_dest):
    """Create slash command files in ~/.claude/commands/."""
    print_step(2, 4, "Creating slash commands")

    commands_dir.mkdir(parents=True, exist_ok=True)

    plugin_path_posix = str(plugin_dest).replace("\\", "/")
    created = 0

    for skill_dir_name, command_name in SKILL_COMMANDS.items():
        skill_file = source / "skills" / skill_dir_name / "SKILL.md"
        if not skill_file.exists():
            print_warn(f"Skill file not found: {skill_file}")
            continue

        content = skill_file.read_text(encoding="utf-8")

        # Parse the existing YAML frontmatter
        lines = content.split("\n")
        description = ""
        body_start = 0

        if lines[0].strip() == "---":
            for i, line in enumerate(lines[1:], 1):
                if line.strip() == "---":
                    body_start = i + 1
                    break
                if line.startswith("description:"):
                    description = line.split(":", 1)[1].strip().strip('"').strip("'")

        body = "\n".join(lines[body_start:])

        # Replace plugin-relative path references with absolute paths
        body = body.replace("${CLAUDE_PLUGIN_ROOT}", plugin_path_posix)
        body = body.replace(
            "relative to this SKILL.md file",
            f"at {plugin_path_posix}"
        )
        body = body.replace(
            "the plugin's `scripts/` directory",
            f"the plugin's `scripts/` directory at `{plugin_path_posix}/scripts/`"
        )
        body = body.replace(
            "the plugin's `agents/` directory",
            f"the plugin's `agents/` directory at `{plugin_path_posix}/agents/`"
        )
        body = body.replace(
            "the plugin's `templates/` directory",
            f"the plugin's `templates/` directory at `{plugin_path_posix}/templates/`"
        )

        # Update cross-references from old /tdd-gen-* to /2-design-tdd-*
        body = body.replace("/tdd-gen-setup", "/2-design-tdd-setup")
        body = body.replace("/tdd-gen-generate", "/2-design-tdd-generate")
        body = body.replace("/tdd-gen-check-prereqs", "/2-design-tdd-check-prereqs")
        body = body.replace("/tdd-gen-convert-to-word", "/2-design-tdd-convert-to-word")
        body = body.replace("/tdd-gen-setup-ralph", "/2-design-tdd-setup-ralph")
        # Also handle colon-style refs
        body = body.replace("/tdd-gen:setup", "/2-design-tdd-setup")
        body = body.replace("/tdd-gen:generate", "/2-design-tdd-generate")
        body = body.replace("/tdd-gen:check-prereqs", "/2-design-tdd-check-prereqs")
        body = body.replace("/tdd-gen:convert-to-word", "/2-design-tdd-convert-to-word")
        body = body.replace("/tdd-gen:setup-ralph", "/2-design-tdd-setup-ralph")

        # Build the command file with proper frontmatter
        command_content = f"---\ndescription: {description}\n---\n{body}"

        # For skills that accept arguments, add $ARGUMENTS support
        if skill_dir_name in SKILLS_WITH_ARGS:
            heading_end = command_content.find("\n", command_content.find("# "))
            if heading_end > 0:
                command_content = (
                    command_content[:heading_end + 1]
                    + "\nUser arguments: $ARGUMENTS\n"
                    + command_content[heading_end + 1:]
                )

        command_path = commands_dir / f"{command_name}.md"
        command_path.write_text(command_content, encoding="utf-8")
        print_ok(f"Created: /{command_name}")
        created += 1

    print_ok(f"Created {created} slash commands in: {commands_dir}")
    return created > 0


def step3_cleanup_legacy(claude_home, commands_dir):
    """Remove legacy tdd-gen entries (settings, old commands, old plugin dir)."""
    print_step(3, 4, "Cleaning up legacy entries")

    cleaned = False

    # Remove old tdd-gen-* command files if present
    old_commands = [
        "tdd-gen-check-prereqs.md",
        "tdd-gen-setup.md",
        "tdd-gen-generate.md",
        "tdd-gen-convert-to-word.md",
        "tdd-gen-setup-ralph.md",
    ]
    for cmd_file in old_commands:
        cmd_path = commands_dir / cmd_file
        if cmd_path.exists():
            cmd_path.unlink()
            print_ok(f"Removed legacy command: {cmd_file}")
            cleaned = True

    # Remove old plugin directory if present
    old_plugin = claude_home / "plugins" / "tdd-gen"
    if old_plugin.exists():
        shutil.rmtree(old_plugin)
        print_ok("Removed legacy plugin directory: ~/.claude/plugins/tdd-gen/")
        cleaned = True

    # Clean up legacy marketplace/plugin entries from settings.json
    settings_path = claude_home / "settings.json"
    settings = safe_read_json(settings_path)

    if settings:
        settings_changed = False

        if "extraKnownMarketplaces" in settings:
            marketplaces = settings["extraKnownMarketplaces"]
            if "tdd-gen-local" in marketplaces:
                del marketplaces["tdd-gen-local"]
                settings_changed = True
                if not marketplaces:
                    del settings["extraKnownMarketplaces"]

        if "enabledPlugins" in settings:
            enabled = settings["enabledPlugins"]
            for key in list(enabled.keys()):
                if "tdd-gen" in key:
                    del enabled[key]
                    settings_changed = True
            if not enabled:
                del settings["enabledPlugins"]

        if settings_changed:
            backup = settings_path.with_suffix(".json.bak")
            if settings_path.exists():
                shutil.copy2(settings_path, backup)
                print_ok(f"Backed up settings to: {backup.name}")
            safe_write_json(settings_path, settings)
            print_ok("Cleaned legacy entries from settings.json")
            cleaned = True

    if not cleaned:
        print_ok("No legacy entries to clean up.")

    return True


def step4_verify(plugin_dest, commands_dir):
    """Verify the installation."""
    print_step(4, 4, "Verifying installation")

    checks = [
        (plugin_dest / ".claude-plugin" / "plugin.json", "Plugin manifest"),
        (plugin_dest / "agents" / "tdd-generation-orchestrator.md", "Orchestrator agent"),
        (plugin_dest / "agents" / "research-specialist.md", "Research agent"),
        (plugin_dest / "agents" / "tdd-planner.md", "Planner agent"),
        (plugin_dest / "agents" / "tdd-generator.md", "Generator agent"),
        (plugin_dest / "scripts" / "md_to_docx.py", "Word conversion script"),
        (plugin_dest / "scripts" / "setup_ralph_review.py", "Ralph setup script"),
        (plugin_dest / "templates" / "TDD_Template_Blank.docx", "TDD template"),
        (plugin_dest / "hooks" / "hooks.json", "Hooks configuration"),
    ]

    # Check all 5 skill directories
    for skill_dir_name in SKILL_COMMANDS:
        checks.append((
            plugin_dest / "skills" / skill_dir_name / "SKILL.md",
            f"Skill: {skill_dir_name}"
        ))

    # Check all 5 slash commands
    for skill_dir_name, command_name in SKILL_COMMANDS.items():
        checks.append((
            commands_dir / f"{command_name}.md",
            f"Command: /{command_name}"
        ))

    all_ok = True
    for path, label in checks:
        if path.exists():
            print_ok(label)
        else:
            print_fail(f"{label} — not found at {path}")
            all_ok = False

    return all_ok


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    print_banner()

    if "--help" in sys.argv or "-h" in sys.argv:
        print(__doc__)
        return 0

    # Show system info
    print(f"  System:    {platform.system()} {platform.release()}")
    print(f"  Python:    {sys.version.split()[0]}")
    print(f"  Home:      {Path.home()}")

    # Paths
    source = get_plugin_source()
    claude_home = get_claude_home()
    plugins_dir = claude_home / "plugins"
    plugin_dest = plugins_dir / PLUGIN_NAME
    commands_dir = claude_home / "commands"

    print(f"  Source:    {source}")
    print(f"  Plugin:    {plugin_dest}")
    print(f"  Commands:  {commands_dir}")

    # Verify this is actually the plugin directory
    if not (source / ".claude-plugin" / "plugin.json").exists():
        print_fail("\nCould not find .claude-plugin/plugin.json in the current directory.")
        print_fail("Make sure you're running this script from inside the 2-design-tdd/ folder.")
        return 1

    print()
    if not ask_yes_no("Install the 2-design-tdd plugin for Claude Code?"):
        print("\n  Installation cancelled.")
        return 0

    # Run installation steps
    ok = True
    ok = step1_copy_plugin(source, plugin_dest) and ok
    ok = step2_create_commands(source, commands_dir, plugin_dest) and ok
    ok = step3_cleanup_legacy(claude_home, commands_dir) and ok
    ok = step4_verify(plugin_dest, commands_dir) and ok

    # Final report
    print()
    if ok:
        print("  ╔══════════════════════════════════════════════════════════╗")
        print("  ║   Installation complete!                                 ║")
        print("  ╚══════════════════════════════════════════════════════════╝")
        print()
        print("  The plugin will load automatically when you start Claude Code.")
        print()
        print("  NEXT STEPS:")
        print("  ─────────────────────────────────────────────────────────")
        print("  1. Open a terminal in your project directory")
        print("  2. Start Claude Code:  claude")
        print("  3. Set up your workspace:")
        print("       /2-design-tdd-setup")
        print("  4. Place your FSD/FDD document in TDD Input/Requirement/")
        print("  5. Generate your TDD:")
        print("       /2-design-tdd-generate")
        print()
        print("  ALL COMMANDS (5):")
        print("  ─────────────────────────────────────────────────────────")
        print("    /2-design-tdd-setup            — initialize workspace")
        print("    /2-design-tdd-check-prereqs    — verify environment")
        print("    /2-design-tdd-generate         — full 7-phase pipeline")
        print("    /2-design-tdd-convert-to-word  — markdown to Word")
        print("    /2-design-tdd-setup-ralph      — rework workspace")
        print()
    else:
        print("  ╔══════════════════════════════════════════════════════════╗")
        print("  ║   Installation completed with warnings.                  ║")
        print("  ╚══════════════════════════════════════════════════════════╝")
        print()
        print("  Some checks failed. The plugin may still work.")
        print("  Try starting Claude Code and running:  /2-design-tdd-check-prereqs")
        print()

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
