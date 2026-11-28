import uvicorn
from dotenv import load_dotenv

# Read settings from the project's .env (OLLAMA_*, GENERATED_CV_DIR, ...) before anything reads them.
load_dotenv()

from api.app import create_app  # noqa: E402

if __name__ == "__main__":
    # 127.0.0.1 only: the local API must not be reachable from the network.
    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
