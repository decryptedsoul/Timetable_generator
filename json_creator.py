import json

def remove_json_duplicates(input_filename, output_filename):
    try:
        # Load the original timetable data
        with open(input_filename, 'r') as file:
            data = json.load(file)

        seen = set()
        unique_list = []

        for entry in data:
            # Convert dictionary to a sorted JSON string to make it hashable for comparison
            # 'sort_keys=True' ensures that { 'a': 1, 'b': 2 } matches { 'b': 2, 'a': 1 }
            entry_fingerprint = json.dumps(entry, sort_keys=True)

            if entry_fingerprint not in seen:
                unique_list.append(entry)
                seen.add(entry_fingerprint)

        # Save the unique entries to a new JSON file
        with open(output_filename, 'w') as outfile:
            json.dump(unique_list, outfile, indent=4)

        print(f"Success! Processed {len(data)} items.")
        print(f"Removed {len(data) - len(unique_list)} duplicates.")
        print(f"Unique records saved to: {output_filename}")

    except FileNotFoundError:
        print("Error: The input file was not found.")
    except json.JSONDecodeError:
        print("Error: The file is not a valid JSON format.")

# Execute the function
remove_json_duplicates(
    'data\FAST NUCES - Karachi Campus - SPRING 2026 TimeTable (All BS Programs)  - MONDAY.json', 
    'Cleaned_TimeTable_MONDAY.json'
)