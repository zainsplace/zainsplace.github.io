"""Export the BTEC IT revision notes as Gizmo decks, word for word.

Writes one JSON file with every deck to load into Gizmo (app.gizmo.ai):
a top-level deck per spec section, a sub-deck per spec topic, and an
"Exam practice" sub-deck per section built from the unsealed 1-4 mark exam
questions. Each sub-deck's "paste" text goes into Gizmo's Magic Import
(Paste notes), which generates the cards.

Usage: python tools/gizmo_export.py OUT.json
"""
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "revision" / "data"
UNITS = [("unit1", "U1", "abcdef", "blue"), ("unit2", "U2", "abcd", "red")]
MAX_EXAM_MARKS = 4


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def plain(text):
    """Drop the site's **bold** markers; Gizmo cards are plain text."""
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text or "").strip()


def term_note(item):
    lines = [f"{item['term']}", f"{item['definition']}"]
    for fact in item.get("keyFacts", []):
        lines.append(f"• {fact}")
    if item.get("examples"):
        lines.append(f"Example: {item['examples']}")
    if item.get("examTip"):
        lines.append(f"Exam tip: {item['examTip']}")
    return "\n".join(lines)


def exam_card(q, scenarios):
    scen = scenarios.get(q.get("scenario"), {})
    parts = []
    if scen.get("title"):
        parts.append(f"Scenario: {scen['title']}")
    if q.get("context"):
        parts.append(plain(q["context"]))
    parts.append(f"{plain(q['question'])} ({q['marks']} mark{'s' if q['marks'] != 1 else ''})")
    ms = q.get("markScheme") or {}
    back = [plain(q.get("modelAnswer", ""))]
    if ms.get("points"):
        # "chain" schemes give [identify, expand] pairs; "points" give strings.
        pts = [" → ".join(plain(s) for s in p) if isinstance(p, list) else plain(p) for p in ms["points"]]
        back.append("Mark scheme: " + "; ".join(pts))
    if q.get("traps"):
        back.append("Watch out: " + " ".join(plain(t) for t in q["traps"]))
    return {"front": "\n".join(parts), "back": "\n\n".join(b for b in back if b), "code": q["code"]}


def export():
    decks = []
    for unit, tag, letters, colour in UNITS:
        cards_by_code = {}
        for c in load(DATA / unit / "flashcards.json")["cards"]:
            cards_by_code.setdefault(c["code"], []).append(c)
        qbank = load(DATA / unit / "questions.json")
        sealed = {s for p in qbank["papers"] if p.get("sealed") for s in p["scenarios"]}
        scenarios = {s["id"]: s for s in qbank["scenarios"]}

        for letter in letters:
            sec = load(DATA / unit / f"{letter}.json")
            deck = {
                "name": f"{tag} {sec['section']} · {sec['title']}",
                "colour": colour,
                "subdecks": [],
            }
            for topic in sec["topics"]:
                cards, notes = [], []
                for sub in topic["subtopics"]:
                    for item in sub["items"]:
                        own = cards_by_code.get(item["code"])
                        if own:
                            cards += [{"front": plain(c["front"]), "back": plain(c["back"]), "code": item["code"]} for c in own]
                        else:
                            cards.append({"front": item["term"], "back": item["definition"], "code": item["code"]})
                        notes.append(term_note(item))
                deck["subdecks"].append({
                    "name": f"{topic['code']} · {topic['title']}",
                    "cards": cards,
                    "paste": f"{topic['code']} {topic['title']}\n\n" + "\n\n".join(notes),
                })
            exam = [
                exam_card(q, scenarios)
                for q in qbank["questions"]
                if q["section"] == sec["section"]
                and q.get("scenario") not in sealed
                and q["marks"] <= MAX_EXAM_MARKS
            ]
            if exam:
                paste = "\n\n".join(f"Question: {c['front']}\nAnswer: {c['back']}" for c in exam)
                deck["subdecks"].append({"name": f"{sec['section']} · Exam practice", "cards": exam, "paste": paste})
            decks.append(deck)
    return decks


if __name__ == "__main__":
    out = Path(sys.argv[1])
    decks = export()
    out.write_text(json.dumps(decks, ensure_ascii=False, indent=1), encoding="utf-8")
    for d in decks:
        print(d["name"], [(s["name"].split(" · ")[0], len(s["paste"])) for s in d["subdecks"]])
