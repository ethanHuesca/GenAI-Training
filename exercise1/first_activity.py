# 1. Create an LLM instance Instantiate an LLM using any of the following providers or libraries:
# * Azure OpenAI * langchain-openai * Groq * langchain-groq * Any other equivalent GenAI library
# Perform a simple call to validate that the model is working correctly.

# pip install langchain-groq python-dotenv
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_groq import ChatGroq

BASE_DIR = Path(__file__).resolve().parent

def get_llm() -> ChatGroq:
  load_dotenv(BASE_DIR / ".env")
  load_dotenv(BASE_DIR.parent / ".env")
  load_dotenv(BASE_DIR.parent / "exercise2" / ".env")
  api_key = os.getenv("GROQ_API_KEY")
  if not api_key:
    raise EnvironmentError("GROQ_API_KEY is missing. Set it in exercise1/.env or exercise2/.env.")
  return ChatGroq(
    model=os.getenv("MODEL_NAME", "openai/gpt-oss-20b"),
    api_key=api_key,
    temperature=0,
  )
# 2. Design an efficient prompt
# Create a prompt that:
# * Accepts free text input from the user
# * Instructs the LLM to generate a summary of the provided text
# * Clearly defines the expected output structure

def generate_summary(text):
    prompt = f"""
    Summarize the following text into one very short sentence.

    {text}

    Requirements:
    - Use no more than 30 words.
    - Include only the single main idea.
    - Omit background details, numbers, examples, and descriptive phrases.
    - Return only the summary sentence.
    """
    response = get_llm().invoke(prompt)
    return response.content

# Example usage
input_text = """A walk to Mount Vesuvius is a journey through one of the most fascinating landscapes in Italy, where nature and history are deeply intertwined. Rising above the Bay of Naples, Vesuvius is the only active volcano on mainland Europe and one of the most studied volcanoes in the world. The excursion usually begins within Vesuvius National Park, a protected area known for its unique ecosystem, volcanic soils, and panoramic viewpoints overlooking Naples, Capri, and the Tyrrhenian Sea. From the very start, the terrain reminds visitors that they are walking on a living volcano shaped by centuries of eruptions.
As the path ascends, the scenery gradually changes from Mediterranean vegetation to darker, rockier ground composed of solidified lava and volcanic ash. The soil is rich in minerals, which explains why the surrounding areas are famous for vineyards and agriculture, particularly grapes used to produce Lacryma Christi wine. Along the trail, informational signs explain the geology of the volcano, its eruption cycles, and the types of lava flows that have formed its slopes. The air becomes thinner, and occasional sulfur smells hint at the geological activity beneath the surface.
Approaching the crater, the landscape becomes both dramatic and surreal. The ground is almost lunar in appearance, with shades of black, red, and gray created by layers of volcanic material. Upon reaching the rim, hikers are rewarded with a breathtaking view into the massive crater, which is several hundred meters wide and releases small amounts of steam through fissures scattered along its walls. Standing there, it is easy to grasp the immense power contained within the mountain and to feel a deep respect for the forces of the Earth.
Mount Vesuvius is inseparable from its historical legacy, most famously the catastrophic eruption of 79 AD that buried the Roman cities of Pompeii, Herculaneum, and Stabiae under ash and pumice. Walking along the volcano, visitors often reflect on how this same path was once shaped by ancient eruptions that changed human history forever. The contrast between the calm present-day hike and the violent events of the past creates a powerful emotional experience that combines curiosity, awe, and reflection.
The walk down offers a final opportunity to absorb the sweeping views of the Naples metropolitan area, home to millions of people living under the watch of the volcano. As the sun reflects off the sea and the city below, the experience feels both humbling and unforgettable. A walk to Mount Vesuvius is not just a physical hike, but an immersive encounter with geology, history, and the delicate balance between human life and natural forces."""

if __name__ == "__main__":
  try:
    response = get_llm().invoke("Where is the Eiffel Tower located?")
    print(response.content)
    print(" ")
    print("----------------------------------------------------")
    print(" ")
    summary = generate_summary(input_text)
    print(summary)
  except EnvironmentError as error:
    print(f"ERROR: {error}")

# 3. Enforce JSON output
# The response from the LLM must always be returned as valid JSON, regardless of the input text.
# Example (illustrative only):

# ```
# {
#   "summary": "Short summary of the input text"
# }
# ```

def generate_summary_json(text):
    prompt = f"""
    Summarize the following text into one very short sentence and return the result as valid JSON.

    {text}

    Requirements:
    - Use no more than 40 words.
    - Include only the single main idea.
    - Omit background details, numbers, examples, and descriptive phrases.
    - Return the summary in the following JSON format:
      {{
        "summary": "Your summary here",
        "continuation": "Your summary continuation here"
      }}
    - Use multiline JSON format for better readability.
    - Use half the words for the "summary" field and the other half for the "continuation" field.
    """
    response = get_llm().invoke(prompt)
    return response.content

if __name__ == "__main__":
  try:
    summary_json = generate_summary_json(input_text)
    print(summary_json)
    print(" ")
    print("----------------------------------------------------")
    print(" ")
  except EnvironmentError as error:
    print(f"ERROR: {error}")