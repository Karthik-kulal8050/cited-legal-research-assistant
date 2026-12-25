import json
from pathlib import Path

path = Path(__file__).parent / "results.json"

with open(path, "r", encoding="utf-8") as file:
    data = json.load(file)

for result in data["results"]:
    if result["recall_at_5"] < 1:
        print("\n" + "=" * 65)
        print("QUESTION:", result["id"])
        print(result["question"])

        print("\nEXPECTED SECTIONS:")
        print(result["expected_section_numbers"])

        print("\nRETRIEVED SECTIONS:")

        for rank, item in enumerate(result["retrieved"], start=1):
            print(
                f"{rank}. {item['document_title']} | "
                f"Section {item['section_number']} | "
                f"Score: {item['score']:.4f}"
            )

        print("\n" + "=" * 65)