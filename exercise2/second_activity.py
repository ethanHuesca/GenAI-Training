# 1. Create a Dataset (at least 30 short documents/ texts) that cover different
# samples of the categories mentioned above.
# You may store them as .txt or PDFs or just strings in a notebook.
# Tip
# If you don't want to read the content of documents, you can ask copilot or any LLM to generate pieces of text that fit the categories above. (For training purposes only)

import json
import os
from pathlib import Path #library to handle file paths

from groq import Groq
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

#variables for document loading and model configuration
BASE_DIR = Path(__file__).parent
DATASET_DIR = BASE_DIR / "dataset_second_act_test"
MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-oss-20b")

# 2. Load documents
# Use any available library to extract/read the content of the files.PyPdf, .txt standard file read.,

def load_txt_documents(folder_path: Path) -> list[dict[str, str]]: #folder_path is the path to the folder containing the .txt files, returns a list of dictionaries with file names and content
	"""Load all .txt files from a folder and return filename + content."""
	documents: list[dict[str, str]] = []

	for file_path in sorted(folder_path.glob("*.txt")):
		content = file_path.read_text(encoding="utf-8").strip() #read_text reads the content of the file
		documents.append({"file_name": file_path.name, "content": content})

	return documents

# 3. Prompt Design (classification + JSON enforcement)
# You may use either:
# Option A (1-call): classify category and sub-category in a single prompt
# Option B (2-call chain): first choose category, then choose sub-category constrained by category
# Option B tends to reduce Hallucionation risk.
# Notes
# If the text does not fit in any of the category, map the text to the more appropiate category
# Other categories outside the list above are not allowed.
# Output
# Return strictly valid json object like this:
# {
# "document_name": "",
# "category": "",
# "sub-category: ""
# }
# Examples
# {"document_name":"example.txt","category":"Reviews","sub_category":"Positive"}
# {"document_name":"example.txt","category":"Finance & Expenses","sub_category":"Budget planning"}

# Classify documents using Groq
# For each document, send the content to Groq and request a category and sub-category classification based on the categories defined in the prompt. Ensure that the response is always returned as valid JSON, regardless of the input text.

def classify_document(client: Groq, file_name: str, content: str) -> dict:
	"""Send one document to Groq in 2-call chain: first category, then sub-category."""
	
	# Define allowed categories and their sub-categories
	category_map = {
		"Reviews": ["Positive", "Negative", "Neutral"],
		"Marketing & Promotion": ["Product Promotion", "Service Promotion", "Discount - Offer", "Brand awareness"],
		"Academic": ["History", "Ethics", "Business", "Geography"],
		"Sports/Leagues": ["American Football / NFL", "Basketball / MLB", "Soccer / MLS", "Hockey / NHL", "Women Basketball / WNBA"],
		"Finance & Expenses": ["Personal expenses", "Business expenses", "Travel expenses", "Budget planning"],
	}
	
	# Call 1: Determine the category
	category_prompt = f"""
You are a text classifier. Your task is to determine which category this text belongs to.

Allowed Categories:
- Reviews
- Marketing & Promotion
- Academic
- Sports/Leagues
- Finance & Expenses

If the text does not fit perfectly, map it to the most appropriate category.
Other categories outside the list are not allowed.

Return valid JSON with only these keys:
- category

Text:
{content}
""".strip()

	response1 = client.chat.completions.create(
		model=MODEL_NAME,
		messages=[
			{"role": "system", "content": "You are a precise JSON-only classifier."},
			{"role": "user", "content": category_prompt},
		],
		temperature=0,
	)

	raw_category = response1.choices[0].message.content
	try:
		category_result = json.loads(raw_category)
		category = category_result.get("category", "Unknown")
	except json.JSONDecodeError:
		category = "Unknown"

	# Validate category against allowed list
	if category not in category_map:
		category = "Unknown"

	# Call 2: Determine the sub-category constrained by the chosen category
	allowed_subcats = category_map.get(category, [])
	subcats_str = ", ".join(allowed_subcats) if allowed_subcats else "N/A"

	subcategory_prompt = f"""
You are a text classifier. You have determined the category is: {category}

Now determine the sub-category that best fits this text.

Allowed Sub-categories for {category}:
{subcats_str}

Return valid JSON with only these keys:
- sub_category

Text:
{content}
""".strip()

	response2 = client.chat.completions.create(
		model=MODEL_NAME,
		messages=[
			{"role": "system", "content": "You are a precise JSON-only classifier."},
			{"role": "user", "content": subcategory_prompt},
		],
		temperature=0,
	)

	raw_subcategory = response2.choices[0].message.content
	try:
		subcategory_result = json.loads(raw_subcategory)
		sub_category = subcategory_result.get("sub_category", "Unknown")
	except json.JSONDecodeError:
		sub_category = "Unknown"

	# Validate sub_category is in the allowed list for this category
	if sub_category not in allowed_subcats:
		sub_category = allowed_subcats[0] if allowed_subcats else "Unknown"

	return {
		"document_name": file_name,
		"category": category,
		"sub_category": sub_category,
	}


def main() -> None:
	api_key = os.getenv("GROQ_API_KEY")
	if not api_key:
		raise ValueError("Missing GROQ_API_KEY environment variable.")

	if not DATASET_DIR.exists():
		raise FileNotFoundError(f"Dataset folder not found: {DATASET_DIR}")

	documents = load_txt_documents(DATASET_DIR)
	if not documents:
		raise ValueError(f"No .txt files found in: {DATASET_DIR}")

	client = Groq(api_key=api_key)
	results = []

	print(f"Loaded {len(documents)} documents. Classifying with Groq...\n")

	for doc in documents:
		result = classify_document(client, doc["file_name"], doc["content"])
		results.append(result)
		print(f"- {result.get('document_name')} -> {result.get('category')} / {result.get('sub_category')}")

	output_path = BASE_DIR / "classification_results_test.json"
	output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

	print(f"\nDone. Saved results to: {output_path}")


if __name__ == "__main__":
	main()
