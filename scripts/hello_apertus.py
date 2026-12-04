"""Hello-world check for Apertus inference access. See docs/setup-inference.md.

Run from the repo root, with the virtual environment active:

    python scripts/hello_apertus.py

Prints a short greeting from the model named in LLM_NAME.
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # finds .env by walking up from this file's directory to the repo root

client = OpenAI(
    base_url=os.environ["LLM_BASE_URL"],
    api_key=os.environ["LLM_API_KEY"],
)
r = client.chat.completions.create(
    model=os.environ["LLM_NAME"],
    messages=[{"role": "user", "content": "Grüezi!"}],
)
print(r.choices[0].message.content)
