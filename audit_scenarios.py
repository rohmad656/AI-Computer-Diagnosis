import zipfile
import json
from collections import Counter

zf = zipfile.ZipFile("SKENARIO-ABSURD-JSON-dan-PYTHON.zip", "r")

# Read the JSON file fully
json_content = zf.read("skenario_tak_lazim.json")
data = json.loads(zf.read("skenario_tak_lazim.json").decode("utf-8"))
scenarios = data["skenario_tak_lazim"]

print(f"Total scenarios: {len(scenarios)}")

# Check IDs
ids = [sc.get("id", "") for sc in scenarios]
print(f"Total scenarios: {len(scenarios)}")
print(f"Unique IDs: {len(set(ids))} out of {len(ids)}")

# Check for missing/extra IDs
expected_ids = [f"UNU-{i:02d}" for i in range(1, 53)]
ids = [sc.get("id", "") for sc in scenarios]
missing = [id_ for id_ in expected_ids if id_ not in ids]
extra = [id_ for id_ in ids if id_ not in expected_ids]
print(f"Missing IDs: {missing}")
print(f"Extra IDs: {extra}")

# Check required fields
required_fields = ["id", "tipe", "judul", "ideal_status", "ideal_diagnosis", "true_categories", 
                   "initial_symptoms", "simulated_results", "tipe", "tema", "catatan"]
for i, sc in enumerate(scenarios):
    missing = [f for f in required_fields if f not in sc]
    if missing:
        print(f"  {sc.get('id', f'index_{i}')}: missing fields: {missing}")

# Check ideal_status distribution
from collections import Counter
ideal_statuses = [sc.get("ideal_status") for sc in scenarios]
status_counts = Counter(ideal_statuses)
print(f"ideal_status distribution: {dict(status_counts)}")

# Check tipe distribution
tipe_counts = Counter(sc.get("tipe") for sc in scenarios)
print(f"tipe distribution: {dict(tipe_counts)}")

# Check all initial_symptoms exist in KB
import json
with open("data/symptoms.json") as f:
    kb_symptoms = {s["id"] for s in json.load(f)["symptoms"]}

# Check all simulated_results reference valid test IDs
with open("data/diagnostic_tests.json") as f:
    kb_tests = {t["id"] for t in json.load(f)["tests"]}

missing_symptoms = set()
missing_tests = set()
for sc in zf.read("skenario_tak_lazim.json").decode("utf-8"):
    pass

# Actually parse the JSON properly
scenarios_data = json.loads(zf.read("skenario_tak_lazim.json").decode("utf-8"))["scenarios"]

missing_symptoms = set()
missing_tests = set()
for sc in scenarios:
    for sid in sc.get("initial_symptoms", []):
        if sid not in kb_symptoms:
            missing_symptoms.add(sid)
    for tid in sc.get("simulated_results", {}):
        if tid not in kb_tests:
            missing_tests.add(tid)

print(f"Missing symptoms in KB: {missing_symptoms}")
print(f"Missing tests in KB: {missing_tests}")

# Check categories
all_categories = set()
for sc in scenarios:
    for cat in sc.get("true_categories", []):
        all_categories.add(cat)
print(f"Categories used: {all_categories}")

# Check ideal_status distribution
ideal_statuses = [sc.get("ideal_status") for sc in scenarios]
status_counts = Counter(ideal_statuses)
print(f"ideal_status distribution: {dict(status_counts)}")

# Check tipe distribution
tipe_counts = Counter(sc.get("tipe") for sc in scenarios)
print(f"tipe distribution: {dict(tipe_counts)}")

# Check all simulated_results test IDs
all_test_ids = set()
for sc in scenarios:
    for tid in sc.get("simulated_results", {}):
        if tid not in kb_tests:
            print(f"  {sc['id']}: Unknown test ID {tid}")
        all_test_ids.add(tid)

print(f"All test IDs used: {sorted(all_test_ids)}")
print(f"KB test IDs: {sorted(kb_tests)}")

# Check for specific scenarios
special_cases = ["UNU-25", "UNU-30", "UNU-36", "UNU-37", "UNU-38", "UNU-39", "UNU-40", "UNU-41", "UNU-42", "UNU-43", "UNU-44", "UNU-45", "UNU-46", "UNU-47", "UNU-48", "UNU-49", "UNU-50", "UNU-51", "UNU-52"]
for uid in ["UNU-25", "UNU-30", "UNU-36", "UNU-37", "UNU-38", "UNU-39", "UNU-40", "UNU-41", "UNU-42", "UNU-43", "UNU-44", "UNU-45", "UNU-46", "UNU-47", "UNU-48", "UNU-49", "UNU-50", "UNU-51", "UNU-52"]:
    sc = next((s for s in scenarios if s.get("id") == uid), None)
    if sc:
        print(f"  {uid}: tipe={sc.get('tipe')}, ideal_status={sc.get('ideal_status')}, categories={sc.get('true_categories')}, initial={sc.get('initial_symptoms')}, sim={sc.get('simulated_results')}")
    else:
        print(f"  {uid}: NOT FOUND")

# Check categories used
all_categories = set()
for sc in scenarios:
    for cat in sc.get("true_categories", []):
        all_categories.add(cat)
print(f"Categories used: {all_categories}")

# Check all simulated_results test IDs
all_test_ids = set()
for sc in scenarios:
    for tid in sc.get("simulated_results", {}):
        if tid not in kb_tests:
            print(f"  {sc['id']}: Unknown test ID {tid}")
        all_test_ids.add(tid)

print(f"All test IDs used: {sorted(all_test_ids)}")
print(f"KB test IDs: {sorted(kb_tests)}")

# Check ideal_status distribution
ideal_statuses = [sc.get("ideal_status") for sc in scenarios]
status_counts = Counter(ideal_statuses)
print(f"Ideal status distribution: {dict(Counter(ideal_statuses))}")

# Check tipe distribution
tipe_counts = Counter(sc.get("tipe") for sc in scenarios)
print(f"tipe distribution: {dict(tipe_counts)}")

# Print all scenarios
print("\n=== ALL SCENARIOS ===")
for sc in scenarios:
    print(f"  {sc['id']}: tipe={sc.get('tipe')}, ideal_status={sc.get('ideal_status')}, ideal_diagnosis={sc.get('ideal_diagnosis')}, cats={sc.get('true_categories')}, initial={sc.get('initial_symptoms')}, sim={sc.get('simulated_results')}")
PYEOF