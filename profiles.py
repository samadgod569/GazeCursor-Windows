"""Local profiles, kept in profiles.json on this PC."""
import json, os, uuid

def _read(path):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return None

def load(home):
    data = _read(os.path.join(home, "profiles.json"))
    if data: return data
    old = _read(os.path.join(home, "profile.json"))       # the single profile from earlier versions
    if old and old.get("username"):
        return dict(active="first", profiles=[dict(old, id="first")])
    return dict(active=None, profiles=[])

def save(home, data):
    path = os.path.join(home, "profiles.json")
    with open(path + ".part", "w", encoding="utf-8") as f: json.dump(data, f)
    os.replace(path + ".part", path)

def active(home):
    data = load(home)
    return next((p for p in data["profiles"] if p["id"] == data["active"]),
                data["profiles"][0] if data["profiles"] else None)

def add(home, name, picture):
    data = load(home)
    pid = uuid.uuid4().hex[:8]
    profile = dict(id=pid, username=name, avatar=None, model=None)
    if picture:
        profile["avatar"] = f"avatar_{pid}.png"
        picture.save(os.path.join(home, profile["avatar"]))
    data["profiles"].append(profile); data["active"] = pid
    save(home, data)
    return profile

def update(home, profile):
    data = load(home)
    data["profiles"] = [profile if p["id"] == profile["id"] else p for p in data["profiles"]]
    save(home, data)

def select(home, pid):
    data = load(home); data["active"] = pid; save(home, data)

def delete(home, profile):
    data = load(home)
    data["profiles"] = [p for p in data["profiles"] if p["id"] != profile["id"]]
    data["active"] = data["profiles"][0]["id"] if data["profiles"] else None
    save(home, data)
    old = os.path.join(home, "profile.json")
    for path in [old] + ([os.path.join(home, profile["avatar"])] if profile.get("avatar") else []):
        if os.path.exists(path): os.remove(path)
