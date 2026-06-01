import re

with open("antigravity_cli_auth_manager.py", "r") as f:
    content = f.read()

pattern = r'def import_account\(args\):[\s\S]*?print\(f"\{UI\.RED\}\[Error\] Import failed: \{e\}\{UI\.RESET\}"\)'

clean_func = """def import_account(args):
    \"\"\"Import account credentials from file.\"\"\"
    if not args:
        print(f"{UI.RED}[Error] Please specify credentials file path.{UI.RESET}")
        return

    creds_path = Path(args[0])
    if not creds_path.exists():
        print(f"{UI.RED}[Error] File not found: {creds_path}{UI.RESET}")
        return

    try:
        with open(creds_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print(f"{UI.RED}[Error] Failed to read credentials: {e}{UI.RESET}")
        return

    creds_list = data if isinstance(data, list) else [data]
    imported = 0

    for creds in creds_list:
        email = creds.get("email")
        if not email and len(args) > 1 and len(creds_list) == 1:
            email = args[1]
            
        if not email or "@" not in email:
            print(f"{UI.RED}[Error] Invalid email format in credentials. Skipping.{UI.RESET}")
            continue

        profile_dir = GEMINI_DIR / "auth_profiles" / email
        profile_dir.mkdir(parents=True, exist_ok=True)

        try:
            access_token = creds.get("access_token") or creds.get("token", {}).get("access_token")
            refresh_token = creds.get("refresh_token") or creds.get("token", {}).get("refresh_token")
            expiry = creds.get("expiry") or creds.get("token", {}).get("expiry")

            if not access_token and refresh_token:
                print(f"  {UI.DIM}Exchanging refresh token for access token for {email}...{UI.RESET}")
                import requests
                from datetime import datetime, timedelta, timezone
                resp = requests.post("https://oauth2.googleapis.com/token", data={
                    "client_id": GOOGLE_CLIENT_ID,
                    "client_secret": GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token"
                }, timeout=10)

                if resp.status_code == 200:
                    tokens = resp.json()
                    access_token = tokens.get("access_token")
                    expiry = (datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat().replace("+00:00", "") + "Z"
                else:
                    print(f"{UI.RED}[Error] Failed to exchange refresh token for {email}. Client ID mismatch or token expired.{UI.RESET}")
                    continue

            if not access_token:
                import shutil
                shutil.copy2(creds_path, profile_dir / "antigravity-oauth-token")
            else:
                standard_creds = {
                    "token": {
                        "access_token": access_token,
                        "token_type": "Bearer",
                        "refresh_token": refresh_token,
                        "expiry": expiry or ((datetime.now(timezone.utc) + timedelta(hours=1)).isoformat() + "Z")
                    },
                    "auth_method": creds.get("auth_method", "consumer"),
                    "email": email
                }
                with open(profile_dir / "antigravity-oauth-token", 'w', encoding='utf-8') as f:
                    json.dump(standard_creds, f, indent=2)

            print(f"{UI.GREEN}[OK] Imported: {email}{UI.RESET}")
            imported += 1
            if not get_active_account():
                switch_to_account(email)
                
        except Exception as e:
            print(f"{UI.RED}[Error] Import failed for {email}: {e}{UI.RESET}")
            
    if imported > 0:
        print(f"\\n{UI.GREEN}[Success] Total {imported} accounts imported successfully.{UI.RESET}")"""

content = re.sub(pattern, clean_func, content)
with open("antigravity_cli_auth_manager.py", "w") as f:
    f.write(content)
