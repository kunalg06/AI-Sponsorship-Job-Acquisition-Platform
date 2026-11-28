import uvicorn

from api.app import create_app

if __name__ == "__main__":
    # 127.0.0.1 only: the local API must not be reachable from the network.
    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
