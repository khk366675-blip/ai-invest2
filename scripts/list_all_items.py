import json

with open("logs/aq_direct_backend.json", encoding="utf-8-sig") as f:
    data = json.load(f)

print(f"Total items: {len(data['items'])}\n")
print("First 5 items:")
for item in data["items"][:5]:
    name = item.get("name", "")
    title = item.get("title", "")
    item_type = item.get("type", "")
    source = item.get("source", "")
    print(f"  {name}: {title}")
    print(f"    type={item_type}, source={source}")
    print()
