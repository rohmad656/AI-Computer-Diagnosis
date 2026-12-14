import zipfile
import json
import sys

zf_path = "SKENARIO-ABSURD-JSON-dan-PYTHON.zip"
zf = zipfile.ZipFile(zf_path, "r")

print("Files in archive:")
for fname in zf.namelist():
    print(f"  {fname}: {zf.getinfo(fname).file_size} bytes")

# Read each file
for fname in zf.namelist():
    print(f"\n=== {fname} ===")
    content = zf.read(fname)
    print(f"Size: {len(zf.read(fname))} bytes")
    content_bytes = zf.read(fname)
    print(content[:500])
    print("---")

# Parse JSON file
json_content = zf.read("skenario_tak_lazim.json")
data = json.loads(json_content.decode("utf-8"))
print(f"JSON root keys: {data.keys() if isinstance(data, dict) else 'not a dict'}")
if isinstance(data, dict) and "skenario_tak_lazim" in data:
    scenarios = data["skenario_tak_lazim"]
    print(f"Number of scenarios: {len(scenarios)}")
    for i, sc in enumerate(scenarios[:5]):
        print(f"  {i+1}. {sc.get('id', 'N/A')}: {sc.get('description', 'N/A')[:60]}...")
        print(f"     ideal_status: {sc.get('ideal_status')}, ideal_diagnosis: {sc.get('ideal_diagnosis')}")
        print(f"     initial_symptoms: {sc.get('initial_symptoms', [])}")
        print(f"     simulated_results: {sc.get('simulated_results', {})}")