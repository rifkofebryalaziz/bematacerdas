import os

# Nonaktifkan semua Xet/CDN, paksa pakai endpoint HF langsung
os.environ["HF_HUB_DISABLE_XET"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "0"
os.environ["HUGGINGFACE_HUB_VERBOSITY"] = "debug"

from huggingface_hub import snapshot_download

print("Downloading model via snapshot_download...")
path = snapshot_download(
    repo_id="sentence-transformers/all-MiniLM-L6-v2",
    ignore_patterns=["*.msgpack", "*.h5", "flax_model*", "tf_model*", "rust_model*"],
)
print(f"Selesai! Model tersimpan di: {path}")   