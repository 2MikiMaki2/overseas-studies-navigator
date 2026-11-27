from dotenv import load_dotenv
from google import genai

load_dotenv()                 # the SDKs don't read .env on their own
client = genai.Client()       # reads GEMINI_API_KEY
response = client.models.generate_content(model="gemini-3.8-flash", contents="Reply with OK.")
print(response.text)