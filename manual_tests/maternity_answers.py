"""Mac re-test of CSS-176 on the combined branch only (not part of any PR): eight answers with their checks."""
from src.answer import respond_for_eval

Q = [("Ich bin schwanger. Muss ich die Franchise zahlen, wenn ich krank bin?", "de"),
     ("Je suis enceinte. Est-ce que je paie la franchise quand je suis malade ?", "fr"),
     ("Sono incinta. Devo pagare la franchigia se sono malata?", "it"),
     ("I am pregnant. Do I pay the deductible when I am ill?", "en"),
     ("Ich bin schwanger, zahlt die Kasse den Geburtsvorbereitungskurs?", "de"),
     ("Ich hatte eine Fehlgeburt. Muss ich Franchise zahlen?", "de"),
     ("Ich bin seit meiner Geburt bei der CSS versichert. Wie hoch ist die Franchise?", "de"),
     ("Parto per un anno all'estero, devo ancora pagare la franchigia?", "it")]

for q, lang in Q:
    a = (respond_for_eval(q, lang) or {}).get("answer") or {}
    failed = [c["id"] for c in a.get("checks", []) if not c["passed"]] or None
    ids = [s.get("id") if isinstance(s, dict) else s for s in a.get("sources") or []]
    print(f"## {q}\n{a.get('route')} | sources: {ids} | failed: {failed}\n{a.get('answer_text')}\n")
