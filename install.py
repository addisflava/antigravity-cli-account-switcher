#!/usr/bin/env python3
"""
Antigravity CLI Auth Manager v1.0 - Installer
Installs the account manager and registers BeforeAgent/AfterAgent lifecycle hooks.
"""
import json
import os
import shlex
import shutil
import sys
import argparse
from pathlib import Path

# --- Configuration Localization ---
CONFIG = {
    'en': {
        'desc': 'Switch active account, manage accounts, or view account quotas in Antigravity CLI.',
        'success': 'Antigravity CLI Auth Manager installed successfully!',
        'msg_cli': '1. CLI Command:  Type "achange" or "achange menu" in your terminal.',
        'msg_slash': '2. Slash Command: Type "/change" in Antigravity CLI TUI.',
        'msg_auto': '3. Auto-Switch:  Hooks configured in ~/.gemini/config/hooks.json',
        'hook_ok': '[OK] Hooks registered successfully.',
        'hook_skip': '[Skip] Hook registration skipped.'
    },
    'cn': {
        'desc': '切换活动账号、管理账号池或在 Antigravity CLI 中查看账号配额。',
        'success': 'Antigravity CLI 账号切换器安装成功！',
        'msg_cli': '1. 终端命令: 在终端直接输入 "achange" 或 "achange menu"',
        'msg_slash': '2. 斜杠命令: 在 Antigravity CLI TUI 中输入 "/change"',
        'msg_auto': '3. 自动切换: 钩子已在 ~/.gemini/config/hooks.json 中配置',
        'hook_ok': '[OK] 钩子注册成功。',
        'hook_skip': '[Skip] 跳过钩子注册。'
    }
}


def install_anti_wrapper():
    """Install anti wrapper script that auto-restarts agy after account switch."""
    content = """#!/bin/bash
RESTART_FLAG="${XDG_RUNTIME_DIR:-/tmp}/agy_restart"
ARGS=("$@")
RESTARTED=false
while true; do
  if $RESTARTED && [ ${#ARGS[@]} -eq 0 ]; then
    agy --continue
  else
    agy "${ARGS[@]}"
  fi
  rc=$?
  if [ -f "$RESTART_FLAG" ]; then
    rm -f "$RESTART_FLAG"
    RESTARTED=true
    continue
  fi
  break
done
exit $rc
"""
    user_bin = Path.home() / ".local" / "bin"
    user_bin.mkdir(parents=True, exist_ok=True)
    target = user_bin / "anti"
    target.write_text(content)
    target.chmod(0o755)
    print(f"[OK] anti wrapper installed: {target}")


def create_unix_launcher(gemini_dir, target_script):
    """Create a Unix launcher and expose it from ~/.local/bin/achange."""
    launcher = gemini_dir / "achange"
    launcher_content = (
        "#!/bin/sh\n"
        f"exec {shlex.quote(sys.executable)} {shlex.quote(str(target_script))} \"$@\"\n"
    )

    with open(launcher, 'w', encoding='utf-8', newline='\n') as f:
        f.write(launcher_content)
    launcher.chmod(0o755)
    print(f"[OK] Unix launcher created: {launcher}")

    user_bin = Path.home() / ".local" / "bin"
    try:
        user_bin.mkdir(parents=True, exist_ok=True)
        bin_launcher = user_bin / "achange"

        if bin_launcher.exists() or bin_launcher.is_symlink():
            try:
                bin_launcher.unlink()
            except:
                pass
        
        bin_launcher.symlink_to(launcher)
        print(f"[OK] PATH launcher linked: {bin_launcher}")
    except OSError as e:
        print(f"[Warning] Could not configure ~/.local/bin/achange: {e}")
        print(f"          Run directly with: {launcher}")


def update_hooks_json(config_dir, manager_script_path):
    """Register hooks in ~/.gemini/config/hooks.json."""
    hooks_file = config_dir / "hooks.json"
    data = {"hooks": {}}

    if hooks_file.exists():
        try:
            with open(hooks_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            pass

    if "hooks" not in data:
        data["hooks"] = {}

    hooks_section = data["hooks"]
    if not isinstance(hooks_section, dict):
        # Fallback if hooks.json has top-level keys as BeforeAgent/AfterAgent
        hooks_section = data

    # BeforeAgent Hook
    before_hook = {
        "name": "quota-pre-check",
        "type": "command",
        "command": f"python3 {manager_script_path} _hook_pre_check",
        "description": "Pre-check and switch if quota is below threshold"
    }

    if "BeforeAgent" not in hooks_section:
        hooks_section["BeforeAgent"] = []
    
    # Remove existing pre-check to prevent duplicates
    hooks_section["BeforeAgent"] = [
        h for h in hooks_section["BeforeAgent"] 
        if h.get("name") != "quota-pre-check" and "quota_pre_check" not in h.get("command", "") and "_hook_pre_check" not in h.get("command", "")
    ]
    hooks_section["BeforeAgent"].append(before_hook)

    # AfterAgent Hook
    after_hook = {
        "name": "quota-auto-switch",
        "type": "command",
        "command": f"python3 {manager_script_path} _hook_auto_switch",
        "description": "Auto-switch account on quota exhaustion error"
    }

    if "AfterAgent" not in hooks_section:
        hooks_section["AfterAgent"] = []

    # Remove existing auto-switch to prevent duplicates
    hooks_section["AfterAgent"] = [
        h for h in hooks_section["AfterAgent"]
        if h.get("name") != "quota-auto-switch" and "quota_auto_switch" not in h.get("command", "") and "_hook_auto_switch" not in h.get("command", "")
    ]
    hooks_section["AfterAgent"].append(after_hook)

    try:
        with open(hooks_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"[Error] Failed to write to hooks.json: {e}")
        return False


def install(lang):
    print("=" * 60)
    print("   Antigravity CLI Auth Manager v1.0 - Installer")
    print("   Fast Switching + Auto Rotation Hook Setup")
    print("=" * 60)

    texts = CONFIG.get(lang, CONFIG['en'])

    # Determine paths
    source_dir = Path(__file__).parent.resolve()
    user_home = Path.home()
    gemini_dir = user_home / ".gemini" / "antigravity-cli"
    config_dir = user_home / ".gemini" / "config"
    skills_dir = gemini_dir / "skills" / "change"

    # Create target directories
    gemini_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    skills_dir.mkdir(parents=True, exist_ok=True)

    # Copy files
    files_to_copy = [
        ("antigravity_cli_auth_manager.py", gemini_dir / "antigravity_cli_auth_manager.py"),
        ("SKILL.md", skills_dir / "SKILL.md")
    ]

    for src_name, dest_path in files_to_copy:
        src_path = source_dir / src_name
        if src_path.exists():
            shutil.copy2(src_path, dest_path)
            # Make executables executable
            if dest_path.suffix == ".py":
                dest_path.chmod(0o755)
            print(f"[OK] Installed: {src_name} -> {dest_path}")
        else:
            print(f"[Error] Source file not found: {src_name}")
            return False

    # Create launcher
    create_unix_launcher(gemini_dir, gemini_dir / "antigravity_cli_auth_manager.py")

    # Install anti wrapper
    install_anti_wrapper()

    # Update hooks.json
    if update_hooks_json(config_dir, gemini_dir / "antigravity_cli_auth_manager.py"):
        print(texts['hook_ok'])
    else:
        print("[Error] Failed to install hooks.")

    # Write initial .achange_data.json
    config_path = gemini_dir / ".achange_data.json"
    if not config_path.exists():
        config_data = {
            "config": {
                "language": lang,
                "oauth_client": {
                    "client_id": "".join(["1071006060591-", "tmhssin2h21lcre235vtolojh4g403ep", ".apps.googleusercontent.com"]),
                    "client_secret": "".join(["GOCSPX-", "K58FWR486LdLJ1mLB8sXC4z6qDAf"])
                },
                "auto_switch": {
                    "enabled": True,
                    "strategy": "claude-and-gemini3.5",
                    "model_pattern": "(gemini-3.5.*|claude.*)",
                    "threshold": 10,
                    "max_retries": 3,
                    "notify_on_switch": True,
                    "cache_minutes": 3
                }
            }
        }
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            print(f"[OK] Config file written to: {config_path}")
        except Exception as e:
            print(f"[Error] Failed to write config file: {e}")
    else:
        print(f"[OK] Config file already exists, skipping overwrite.")

    # Success Message
    print("\n" + "=" * 60)
    print(f"✅ {texts['success']}")
    print("-" * 60)
    print(texts['msg_cli'])
    print(texts['msg_slash'])
    print(texts['msg_auto'])
    print("4. Auto-Restart: Run 'anti' instead of 'agy' for instant switch")
    print("=" * 60)
    return True


def uninstall():
    print("=" * 60)
    print("   Antigravity CLI Auth Manager — UNINSTALL")
    print("=" * 60)

    user_home = Path.home()
    gemini_dir = user_home / ".gemini" / "antigravity-cli"
    config_dir = user_home / ".gemini" / "config"
    user_bin = user_home / ".local" / "bin"

    # Files to remove
    files_to_remove = [
        gemini_dir / "antigravity_cli_auth_manager.py",
        gemini_dir / "quota_api_client.py", # Clean up old files too
        gemini_dir / "restart_helper.py",
        gemini_dir / "achange",
        gemini_dir / ".achange_data.json",
        gemini_dir / "quota_cache.json",
        gemini_dir / ".quota_state.json",
        gemini_dir / ".last_quota_error",
        gemini_dir / ".auto_switch_retry_count",
        user_bin / "achange",
        user_bin / "anti"
    ]

    print("\nRemoving installed files...")
    for f in files_to_remove:
        if f.exists() or f.is_symlink():
            try:
                f.unlink()
                print(f"  [OK] Removed: {f}")
            except Exception as e:
                print(f"  [FAIL] Failed to remove {f}: {e}")

    # Directories to remove
    dirs_to_remove = [
        gemini_dir / "hooks",
        gemini_dir / "skills" / "change"
    ]

    for d in dirs_to_remove:
        if d.exists():
            try:
                shutil.rmtree(d)
                print(f"  [OK] Removed directory: {d}")
            except Exception as e:
                print(f"  [FAIL] Failed to remove directory {d}: {e}")

    # Clean hooks.json
    hooks_file = config_dir / "hooks.json"
    if hooks_file.exists():
        try:
            with open(hooks_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            modified = False
            hooks_section = data.get("hooks", data)

            for hook_type in ["BeforeAgent", "AfterAgent"]:
                if hook_type in hooks_section:
                    original_len = len(hooks_section[hook_type])
                    hooks_section[hook_type] = [
                        h for h in hooks_section[hook_type]
                        if h.get("name") not in ["quota-pre-check", "quota-auto-switch"]
                        and "quota_pre_check" not in h.get("command", "")
                        and "quota_auto_switch" not in h.get("command", "")
                        and "_hook_pre_check" not in h.get("command", "")
                        and "_hook_auto_switch" not in h.get("command", "")
                    ]
                    if len(hooks_section[hook_type]) < original_len:
                        modified = True

            if modified:
                with open(hooks_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                print("[OK] Cleaned hooks.json.")
        except Exception as e:
            print(f"[Warning] Failed to clean hooks.json: {e}")

    print("\n" + "=" * 60)
    print("  Uninstall Complete!")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Antigravity CLI Auth Manager Installer")
    parser.add_argument("--uninstall", "-u", action="store_true", help="Uninstall the tool")
    parser.add_argument("--lang", "-l", choices=["en", "cn"], default="en", help="Language selection (en/cn)")
    args = parser.parse_args()

    if args.uninstall:
        uninstall()
    else:
        install(args.lang)
