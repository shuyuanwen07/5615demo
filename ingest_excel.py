import argparse
import os
import pandas as pd
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "unihub_demo")

client = MongoClient(MONGODB_URI)
db = client[MONGODB_DB]

# Canonical schema fields we aim to fill
FIELDS = ["name","email","country","region","track","year_level","timezone","interests"]

# Header meaning mapping: lowercase, spaces/underscores/punctuation removed for matching
SYNONYMS = {
    "name": ["name","full name","student name","mentor name"],
    "email": ["email","email address","e-mail"],
    "country": ["country","nation"],
    "region": ["region","state","state/region","state or region","aus-state","track region"],
    "track": ["track","program track","stream","group track"],
    "year_level": ["year","year level","yearlevel","grade"],
    "timezone": ["timezone","time zone","utc offset","utc"],
    "interests": ["interests","area of interests *","area of interests","areas of interest","interest","skills/interests"],
}

def norm(s: str) -> str:
    s = str(s).strip().lower()
    keep = []
    for ch in s:
        if ch.isalnum():
            keep.append(ch)
        elif ch in [' ', '_']:
            keep.append(' ')
        else:
            keep.append(' ')
    return " ".join("".join(keep).split())

def guess_field(header: str):
    h = norm(header)
    for field, keys in SYNONYMS.items():
        for k in keys:
            if norm(k) == h or h.startswith(norm(k)) or norm(k) in h:
                return field
    # unmatched -> None
    return None

def parse_interests(val):
    if pd.isna(val):
        return []
    s = str(val).replace("；",";")
    parts = []
    for piece in s.split(","):
        parts.extend([x.strip() for x in piece.split(";")])
    return [p for p in parts if p]

def to_int_or_none(x):
    if pd.isna(x) or str(x).strip() == "":
        return None
    try:
        return int(x)
    except Exception:
        try:
            return int(float(x))
        except Exception:
            return None

def load_sheet(path, collection_name, is_mentor=False):
    df = pd.read_excel(path)
    # build column mapping
    mapping = {}
    for c in df.columns:
        f = guess_field(c)
        if f:
            mapping[c] = f

    recs = []
    for _, row in df.iterrows():
        doc = {f: None for f in FIELDS}
        for src_col, dst_field in mapping.items():
            val = row[src_col]
            if dst_field == "interests":
                doc["interests"] = parse_interests(val)
            elif dst_field == "year_level":
                doc["year_level"] = to_int_or_none(val)
            elif dst_field == "timezone":
                doc["timezone"] = to_int_or_none(val)
            else:
                doc[dst_field] = None if pd.isna(val) else str(val).strip()
        # Mentors interests must be array; already handled
        # minimal cleanup
        if not doc.get("name") and doc.get("email"):
            doc["name"] = doc["email"].split("@")[0]
        recs.append(doc)

    col = db[collection_name]
    col.delete_many({})  # idempotent load for demo
    if recs:
        col.insert_many(recs)
    print(f"Loaded {len(recs)} records into '{collection_name}'.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--students", help="Path to Students Excel")
    parser.add_argument("--mentors", help="Path to Mentors Excel")
    args = parser.parse_args()

    if not args.students and not args.mentors:
        parser.error("Provide at least one of --students / --mentors")

    if args.students:
        load_sheet(args.students, "students", is_mentor=False)
    if args.mentors:
        load_sheet(args.mentors, "mentors", is_mentor=True)

if __name__ == "__main__":
    main()
