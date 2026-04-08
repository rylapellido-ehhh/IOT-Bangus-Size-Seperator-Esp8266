import os
import urllib.request


MODEL_URL = (
    "https://huggingface.co/akridge/yolo11-fish-detector-grayscale/"
    "resolve/main/yolo11n_fish_trained.pt?download=true"
)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "my_model.pt")


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)
    print(f"Downloading model to {MODEL_PATH} ...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    print(f"Saved {MODEL_PATH} ({os.path.getsize(MODEL_PATH)} bytes)")


if __name__ == "__main__":
    main()
