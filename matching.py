# matching.py
from collections import defaultdict
import os

def get_known_tracks():
    env_tracks = os.getenv("TRACKS")
    if env_tracks:
        return [t.strip().upper() for t in env_tracks.split(",") if t.strip()]
    return ["AUS-NSW", "AUS-QLD", "AUS-VIC", "AUS-WA", "BRA"]

def normalize_list(x):
    if x is None:
        return []
    if isinstance(x, list):
        return [str(s).strip() for s in x if str(s).strip()]
    s = str(x)
    parts = [p.strip() for p in s.replace("；", ";").split(",")]
    more = []
    for p in parts:
        more += [q.strip() for q in p.split(";")]
    return [p for p in more if p]

# --- 新增：统一计算“所属分桶(Track)” ---
def get_bucket(doc, tracks):
    # 优先用已导入的 track 字段
    t = (doc.get("track") or "").strip().upper()
    if t in tracks:
        return t

    # 回退：从 region 推导（NSW/QLD/VIC/WA -> AUS-XXX）
    r = (doc.get("region") or "").strip().upper()
    if r in {"NSW", "QLD", "VIC", "WA"}:
        t2 = f"AUS-{r}"
        if t2 in tracks:
            return t2

    # 再回退：从 country 推导（Brazil -> BRA）
    c = (doc.get("country") or "").strip().lower()
    if c in {"brazil", "br", "bra"} and "BRA" in tracks:
        return "BRA"

    return "GLOBAL"

def year_score(a, b):
    ya, yb = a.get("year_level"), b.get("year_level")
    try:
        ya = int(ya) if ya is not None and str(ya).strip() != "" else None
        yb = int(yb) if yb is not None and str(yb).strip() != "" else None
    except Exception:
        return 0
    if ya is None or yb is None:
        return 0
    if ya == yb:
        return 3
    if abs(ya - yb) == 1:
        return 2
    return 0

def country_score(a, b):
    ca = (a.get("country") or "").strip().lower()
    cb = (b.get("country") or "").strip().lower()
    return 2 if ca and cb and ca == cb else 0

def timezone_score(a, b):
    try:
        ta = float(a.get("timezone") or 0)
        tb = float(b.get("timezone") or 0)
    except Exception:
        return 0
    return 1 if abs(ta - tb) <= 2 else 0

def mandatory_ok(a, b):
    ai = set([s.lower() for s in normalize_list(a.get("interests"))])
    bi = set([s.lower() for s in normalize_list(b.get("interests"))])
    min_shared = int(os.getenv("MIN_SHARED_INTEREST", "1"))  # 可在 .env 里调
    return len(ai & bi) >= min_shared

def pair_score(a, b, track, tracks):
    if not mandatory_ok(a, b):
        return -1
    # --- 用桶判断是否在同一目标 track ---
    bucket_a = get_bucket(a, tracks)
    bucket_b = get_bucket(b, tracks)
    if bucket_a != track or bucket_b != track:
        return -1

    score = 0
    score += year_score(a, b)
    if track == "GLOBAL":
        score += country_score(a, b)
        score += timezone_score(a, b)
    return score

def bucket_students(students, tracks):
    buckets = defaultdict(list)
    for s in students:
        buckets[get_bucket(s, tracks)].append(s)
    return buckets

def assign_groups(students, track, min_size, max_size):
    tracks = get_known_tracks()
    if track == "" or track not in tracks + ["GLOBAL"]:
        track = "GLOBAL"
    buckets = bucket_students(students, tracks)
    pool = buckets.get(track, [])

    assigned = set()
    groups = []
    n = len(pool)
    scores = [[0]*n for _ in range(n)]
    for i in range(n):
        for j in range(i+1, n):
            ps = pair_score(pool[i], pool[j], track, tracks)
            scores[i][j] = scores[j][i] = ps

    compat_counts = []
    for i in range(n):
        comp = sum(1 for j in range(n) if i!=j and scores[i][j] >= 0)
        compat_counts.append((comp, len(normalize_list(pool[i].get("interests"))), i))
    ordering = [i for _,__,i in sorted(compat_counts, key=lambda x:(-x[0], -x[1]))]

    for i in ordering:
        if i in assigned:
            continue
        group = [i]; assigned.add(i)
        while len(group) < max_size:
            best_j, best_gain = None, -999
            for j in range(n):
                if j in assigned or j in group:
                    continue
                pair_scores = [scores[j][k] for k in group]
                if all(ps < 0 for ps in pair_scores):
                    continue
                gain = sum(ps for ps in pair_scores if ps >= 0)
                if gain > best_gain:
                    best_gain, best_j = gain, j
            if best_j is None:
                break
            group.append(best_j); assigned.add(best_j)

        if len(group) < min_size:
            for j in range(n):
                if j in assigned or j in group:
                    continue
                if any(scores[j][k] >= 0 for k in group):
                    group.append(j); assigned.add(j)
                    if len(group) >= min_size:
                        break

        groups.append([pool[idx] for idx in group])

    unassigned = [pool[i] for i in range(n) if i not in assigned]
    ui_groups = []
    for gidx, g in enumerate(groups, start=1):
        ui_groups.append({
            "group_id": f"{track}-G{gidx}",
            "members": [
                {
                    "name": m.get("name"),
                    "email": m.get("email"),
                    "country": m.get("country"),
                    "region": m.get("region"),
                    "track": get_bucket(m, tracks),  # 展示归属 track
                    "year_level": m.get("year_level"),
                    "timezone": m.get("timezone"),
                    "interests": m.get("interests"),
                } for m in g
            ]
        })
    return ui_groups, unassigned
