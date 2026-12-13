import json
from datetime import datetime
from pathlib import Path

STORE_PATH = Path.home() / ".solenia_dataprotection" / "telemetry.json"


def load_telemetry() -> dict:
    if not STORE_PATH.exists():
        return {
            "directories": {},  # dir_path -> {"files_count": int, "status": "encrypted"|"decrypted", "updated_at": str}
            "monthly": {},      # "YYYY-MM" -> {"enc_dirs": int, "dec_dirs": int, "enc_files": int, "dec_files": int}
            "totals": {"enc_dirs": 0, "dec_dirs": 0, "enc_files": 0, "dec_files": 0},
        }
    with STORE_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def record_operation(target_path: str, is_dir: bool, action: str, file_count: int) -> dict:
    data = load_telemetry()
    month_key = datetime.now().strftime("%Y-%m")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    m = data["monthly"].setdefault(
        month_key, {"enc_dirs": 0, "dec_dirs": 0, "enc_files": 0, "dec_files": 0}
    )
    t = data["totals"]

    dir_key = str(Path(target_path).resolve()) if is_dir else str(Path(target_path).resolve().parent)

    if action == "encrypt":
        t["enc_files"] += max(0, file_count)
        m["enc_files"] += max(0, file_count)
        if is_dir:
            t["enc_dirs"] += 1
            m["enc_dirs"] += 1
            entry = data["directories"].setdefault(dir_key, {"files_count": 0, "status": "encrypted"})
            entry["files_count"] = max(0, file_count)
            entry["status"] = "encrypted"
            entry["updated_at"] = now_str
    elif action == "decrypt":
        t["dec_files"] += max(0, file_count)
        m["dec_files"] += max(0, file_count)
        if is_dir:
            t["dec_dirs"] += 1
            m["dec_dirs"] += 1
            entry = data["directories"].setdefault(dir_key, {"files_count": 0, "status": "decrypted"})
            entry["files_count"] = 0
            entry["status"] = "decrypted"
            entry["updated_at"] = now_str

    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with STORE_PATH.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return data