from flask import Flask, render_template, request, jsonify
from pymongo import MongoClient
from dotenv import load_dotenv
import os
import uuid
from datetime import datetime

# 我们自己的匹配函数
from matching import assign_groups, get_known_tracks, get_bucket

load_dotenv()
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "unihub_demo")

client = MongoClient(MONGODB_URI)
db = client[MONGODB_DB]

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

@app.get("/api/tracks")
def api_tracks():
    tracks = get_known_tracks()
    counts = {t: 0 for t in tracks + ["GLOBAL"]}
    # 统一用 get_bucket 来分桶（避免 region=NSW 时被丢进 GLOBAL）
    students = list(db.students.find({}, {"_id": 0, "track": 1, "region": 1, "country": 1}))
    for s in students:
        bucket = get_bucket(s, tracks)
        counts[bucket] = counts.get(bucket, 0) + 1
    return jsonify({"tracks": tracks, "counts": counts})

@app.post("/api/assign")
def api_assign():
    """
    计算分组；可选保存：
    body = {
      "track": "AUS-NSW" | "GLOBAL",
      "min_size": 3,
      "max_size": 5,
      "save": true,               # 可选：是否保存
      "run_label": "第一次演示"      # 可选：自定义标签
    }
    """
    data = request.get_json(force=True) or {}
    track = (data.get("track") or "").strip().upper()
    min_size = int(data.get("min_size") or 3)
    max_size = int(data.get("max_size") or 5)
    save = bool(data.get("save") or False)
    run_label = (data.get("run_label") or "").strip()

    students = list(db.students.find({}, {"_id": 0}))
    groups, unassigned = assign_groups(students, track, min_size, max_size)

    resp = {
        "groups": groups,
        "unassigned": unassigned,
    }

    if save:
        run_id = uuid.uuid4().hex
        doc = {
            "run_id": run_id,
            "created_at": datetime.utcnow(),
            "track": track if track else "GLOBAL",
            "params": {"min_size": min_size, "max_size": max_size},
            "counts": {
                "groups": len(groups),
                "members": sum(len(g.get("members", [])) for g in groups),
                "unassigned": len(unassigned),
            },
            "groups": groups,
            "unassigned": unassigned,
            "label": run_label or None,
            "app_version": "demo-1.0",
        }
        db.group_assignments.insert_one(doc)
        resp["saved"] = True
        resp["run_id"] = run_id

    return jsonify(resp)

@app.post("/api/clear")
def api_clear():
    # 如果你以后把“当前分组”存到别的表，这里可以清理。暂时保留占位。
    return jsonify({"ok": True})

# 读取最近一次保存的分组（按 track）
@app.get("/api/groups/latest")
def api_groups_latest():
    track = (request.args.get("track") or "").strip().upper()
    if not track:
        track = "GLOBAL"
    doc = db.group_assignments.find_one(
        {"track": track},
        sort=[("created_at", -1)],
        projection={"_id": 0}
    )
    if not doc:
        return jsonify({"ok": False, "error": "no saved runs for track"}), 404
    return jsonify({"ok": True, "run": doc})

# 列出保存历史（可按 track 过滤）
@app.get("/api/groups/runs")
def api_groups_runs():
    track = (request.args.get("track") or "").strip().upper()
    q = {}
    if track:
        q["track"] = track
    cursor = db.group_assignments.find(q, projection={"_id": 0, "groups": 0, "unassigned": 0}).sort("created_at", -1)
    runs = list(cursor)
    return jsonify({"ok": True, "runs": runs})

if __name__ == "__main__":
    print("### MONGO", MONGODB_URI, MONGODB_DB, flush=True)
    print("### Collections:", client[MONGODB_DB].list_collection_names(), flush=True)
    app.run(debug=True)
