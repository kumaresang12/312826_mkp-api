"""
2-design-tdd Plugin — Uninstaller

Usage:
    python uninstall_plugin.py          (uninstall the plugin)
    python uninstall_plugin.py --help   (show help)

What this script does:
  1. Removes the plugin files from ~/.claude/plugins/2-design-tdd/
  2. Removes the slash commands from ~/.claude/commands/
  3. Cleans up any legacy marketplace/plugin entries from ~/.claude/settings.json
  4. Verifies the uninstallation

This does NOT touch your project workspaces (TDD Input/, TDD Output/,
PROJECT_CONTEXT.md, etc.) — those are in your project directories.
"""

import json
import platform
import shutil
import sys
from pathlib import Path


# ── Configuration ────────────────────────────────────────────────────────────

PLUGIN_NAME = "2-design-tdd"
LEGACY_PLUGIN_NAME = "tdd-gen"
LEGACY_MARKETPLACE_NAME = "tdd-gen-local"

# Current slash command files to remove (all 5)
COMMAND_FILES = [
    "2-design-tdd-setup.md",
    "2-design-tdd-check-prereqs.md",
    "2-design-tdd-generate.md",
    "2-design-tdd-convert-to-word.md",
    "2-design-tdd-setup-ralph.md",
]

# Legacy command files to also remove
LEGACY_COMMAND_FILES = [
    "tdd-gen-check-prereqs.md",
    "tdd-gen-setup.md",
    "tdd-gen-generate.md",
    "tdd-gen-convert-to-word.md",
    "tdd-gen-setup-ralph.md",
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def print_banner():
    print(r"""
  ╔══════════════════════════════════════════════════════════╗
  ║                                                          ║
  ║   2-design-tdd Plugin Uninstaller                        ║
  ║   ───────────────────────────────                        ║
  ║   Removes the 2-design-tdd plugin from Claude Code.      ║
  ║   Your project files are NOT affected.                   ║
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


def ask_yes_no(prompt, default=False):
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
    return Path.home() / ".claude"


def step1_remove_plugin(claude_home):
    """Remove plugin directories."""
    print_step(1, 3, "Removing plugin files")

    removed_any = False

    # Remove current plugin
    plugin_dir = claude_home / "plugins" / PLUGIN_NAME
    if plugin_dir.exists():
        file_count = sum(1 for _ in plugin_dir.rglob("*") if _.is_file())
        shutil.rmtree(plugin_dir)
        print_ok(f"Removed {file_count} plugin files from: {plugin_dir}")
        removed_any = True

    # Remove legacy plugin directory
    legacy_dir = claude_home / "plugins" / LEGACY_PLUGIN_NAME
    if legacy_dir.exists():
        shutil.rmtree(legacy_dir)
        print_ok(f"Removed legacy plugin directory: {legacy_dir}")
        removed_any = True

    # Clean up empty plugins/ directory
    plugins_dir = claude_home / "plugins"
    if plugins_dir.exists():
        marketplace = plugins_dir / "marketplace.json"
        if marketplace.exists():
            marketplace.unlink()
            print_ok("Removed legacy marketplace.json.")
        if not any(plugins_dir.iterdir()):
            plugins_dir.rmdir()
            print_ok("Removed empty plugins/ directory.")

    if not removed_any:
        print_warn("Plugin directories not found — already removed or never installed.")

    return True


def step2_remove_commands(commands_dir):
    """Remove slash command files from ~/.claude/commands/."""
    print_step(2, 3, "Removing slash commands")

    if not commands_dir.exists():
        print_warn("Commands directory not found — no commands to remove.")
        return True

    removed = 0

    # Remove current commands
    for cmd_file in COMMAND_FILES:
        cmd_path = commands_dir / cmd_file
        if cmd_path.exists():
            cmd_path.unlink()
            cmd_name = cmd_file.replace(".md", "")
            print_ok(f"Removed: /{cmd_name}")
            removed += 1

    # Remove legacy commands
    for cmd_file in LEGACY_COMMAND_FILES:
        cmd_path = commands_dir / cmd_file
        if cmd_path.exists():
            cmd_path.unlink()
            cmd_name = cmd_file.replace(".md", "")
            print_ok(f"Removed legacy: /{cmd_name}")
            removed += 1

    if removed == 0:
        print_warn("No command files found — already removed.")
    else:
        print_ok(f"Removed {removed} slash commands.")

    return True


def step3_cleanup_settings(claude_home):
    """Remove any legacy marketplace/plugin entries from ~/.claude/settings.json."""
    print_step(3, 3, "Cleaning up settings")

    settings_path = claude_home / "settings.json"
    settings = safe_read_json(settings_path)

    if not settings:
        print_ok("No settings to clean up.")
        return True

    changed = False

    # Remove legacy marketplace entries
    if "extraKnownMarketplaces" in settings:
        marketplaces = settings["extraKnownMarketplaces"]
        if LEGACY_MARKETPLACE_NAME in marketplaces:
            del marketplaces[LEGACY_MARKETPLACE_NAME]
            changed = True
            print_ok(f"Removed legacy marketplace: {LEGACY_MARKETPLACE_NAME}")
            if not marketplaces:
                del settings["extraKnownMarketplaces"]

    # Remove legacy plugin entries
    if "enabledPlugins" in settings:
        enabled = settings["enabledPlugins"]
        for key in list(enabled.keys()):
            if "tdd-gen" in key or "2-design-tdd" in key:
                del enabled[key]
                changed = True
                print_ok(f"Removed plugin entry: {key}")
        if not enabled:
            del settings["enabledPlugins"]

    if changed:
        backup = settings_path.with_suffix(".json.bak")
        shutil.copy2(settings_path, backup)
        print_ok(f"Backed up settings to: {backup.name}")
        safe_write_json(settings_path, settings)
        print_ok(f"Updated: {settings_path}")
    else:
        print_ok("No legacy entries to clean up.")

    return True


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

    claude_home = get_claude_home()
    plugin_dir = claude_home / "plugins" / PLUGIN_NAME
    legacy_dir = claude_home / "plugins" / LEGACY_PLUGIN_NAME
    commands_dir = claude_home / "commands"

    print(f"  Plugin:    {plugin_dir}")
    print(f"  Commands:  {commands_dir}")
    print()

    # Check if anything to uninstall
    has_current = plugin_dir.exists()
    has_legacy_plugin = legacy_dir.exists()
    has_commands = commands_dir.exists() and any(
        (commands_dir / f).exists() for f in COMMAND_FILES + LEGACY_COMMAND_FILES
    )

    settings_path = claude_home / "settings.json"
    settings = safe_read_json(settings_path)
    has_legacy_settings = (
        LEGACY_MARKETPLACE_NAME in settings.get("extraKnownMarketplaces", {}) or
        any("tdd-gen" in k or "2-design-tdd" in k
            for k in settings.get("enabledPlugins", {}))
    )

    if not has_current and not has_legacy_plugin and not has_commands and not has_legacy_settings:
        print("  2-design-tdd plugin is not installed. Nothing to do.")
        return 0

    # Show what will be removed
    print("  The following will be removed:")
    if has_current:
        file_count = sum(1 for _ in plugin_dir.rglob("*") if _.is_file())
        print(f"    - Plugin files ({file_count} files in {plugin_dir})")
    if has_legacy_plugin:
        print(f"    - Legacy plugin files in {legacy_dir}")
    if has_commands:
        cmd_count = sum(1 for f in COMMAND_FILES + LEGACY_COMMAND_FILES
                       if (commands_dir / f).exists())
        print(f"    - Slash commands ({cmd_count} commands in {commands_dir})")
    if has_legacy_settings:
        print(f"    - Legacy settings entries in {settings_path}")
    print()
    print("  Your project workspaces are NOT affected.")
    print("  (TDD Input/, TDD Output/, PROJECT_CONTEXT.md, etc. stay where they are.)")
    print()

    if not ask_yes_no("Proceed with uninstall?"):
        print("\n  Uninstall cancelled.")
        return 0

    # Run uninstall steps
    ok = True
    ok = step1_remove_plugin(claude_home) and ok
    ok = step2_remove_commands(commands_dir) and ok
    ok = step3_cleanup_settings(claude_home) and ok

    # Final report
    print()
    if ok:
        print("  ╔══════════════════════════════════════════════════════════╗")
        print("  ║   Uninstall complete!                                    ║")
        print("  ╚══════════════════════════════════════════════════════════╝")
        print()
        print("  The 2-design-tdd plugin has been removed from Claude Code.")
        print("  Your project workspaces are untouched.")
        print()
        print("  To reinstall later, run install_plugin.py again.")
        print()
    else:
        print("  ╔══════════════════════════════════════════════════════════╗")
        print("  ║   Uninstall completed with warnings.                     ║")
        print("  ╚══════════════════════════════════════════════════════════╝")
        print()
        print("  Some items could not be removed. Check the warnings above.")
        print()

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
