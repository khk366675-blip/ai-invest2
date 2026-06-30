import json

with open("logs/aq_direct_backend.json", encoding="utf-8-sig") as f:
    data = json.load(f)

print(f"Total items: {len(data['items'])}\n")
print("All items:")
for i, item in enumerate(data["items"], 1):
    name = item.get("name", "N/A")
    code = item.get("code", "N/A")
    item_type = item.get("type", "N/A")
    print(f"{i:2}. {name} ({code}): {item_type}")
