import json

notebook = {
    "cells": [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "# 🎬 CinemaGuard AI — YOLOv8 Model Training on Google Colab\n",
                "This notebook trains a custom **YOLOv8 Phone & Recording Device Detection** model on an Nvidia GPU (T4 / A100), optimized for dark cinema theater surveillance.\n",
                "\n",
                "### Pipeline:\n",
                "1. Setup GPU environment & install dependencies (`ultralytics`, `onnx`)\n",
                "2. Upload/Unzip `yolo_dataset.zip` (1,180+ labeled cinema & phone images)\n",
                "3. Fine-tune YOLOv8 with cinema low-light augmentations\n",
                "4. Evaluate Accuracy & Confusion Matrix\n",
                "5. Export optimized ONNX model (`cinemaguard_best.onnx`) for Raspberry Pi 4 deployment"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 1: Verify GPU & Install Dependencies"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "!nvidia-smi\n",
                "!pip install -q ultralytics onnx onnxslim onnxruntime roboflow inference-sdk"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 2: Upload and Extract Dataset\n",
                "Upload `yolo_dataset.zip` from your local computer."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "import os\n",
                "from google.colab import files\n",
                "\n",
                "if not os.path.exists('/content/yolo_dataset.zip') and not os.path.exists('/content/yolo_dataset'):\n",
                "    print('Please choose yolo_dataset.zip from your computer:')\n",
                "    uploaded = files.upload()\n",
                "\n",
                "if os.path.exists('/content/yolo_dataset.zip') and not os.path.exists('/content/yolo_dataset'):\n",
                "    print('Extracting dataset...')\n",
                "    !unzip -q /content/yolo_dataset.zip -d /content/\n",
                "    print('Dataset extracted successfully!')\n",
                "\n",
                "!ls -la /content/yolo_dataset"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 3: Configure Dataset YAML"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "data_yaml = '''\n",
                "path: /content/yolo_dataset\n",
                "train: images/train\n",
                "val: images/val\n",
                "\n",
                "nc: 1\n",
                "names: ['cell phone']\n",
                "'''\n",
                "\n",
                "with open('/content/yolo_dataset/data.yaml', 'w') as f:\n",
                "    f.write(data_yaml.strip())\n",
                "\n",
                "print('Configured /content/yolo_dataset/data.yaml:')\n",
                "!cat /content/yolo_dataset/data.yaml"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 4: Train YOLOv8 with Cinema Low-Light Augmentations"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "from ultralytics import YOLO\n",
                "\n",
                "# Load official pre-trained base model\n",
                "model = YOLO('yolov8n.pt')\n",
                "\n",
                "# Train model with cinema low-light augmentations\n",
                "results = model.train(\n",
                "    data='/content/yolo_dataset/data.yaml',\n",
                "    epochs=60,               # 50 to 100 epochs recommended\n",
                "    imgsz=640,               # 640px native resolution for small devices\n",
                "    batch=16,\n",
                "    device=0,                # GPU CUDA acceleration\n",
                "    project='/content/runs',\n",
                "    name='cinemaguard_v2',\n",
                "    exist_ok=True,\n",
                "    workers=4,\n",
                "    # Low-light & glare color augmentations\n",
                "    hsv_h=0.015,\n",
                "    hsv_s=0.7,\n",
                "    hsv_v=0.6,\n",
                "    degrees=15.0,\n",
                "    translate=0.12,\n",
                "    scale=0.55,\n",
                "    erasing=0.2,\n",
                "    fliplr=0.5,\n",
                "    verbose=True\n",
                ")\n",
                "\n",
                "print('Training complete!')"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 5: Visualize Accuracy & Confusion Matrix"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "import os\n",
                "from IPython.display import Image, display\n",
                "\n",
                "conf_matrix = '/content/runs/cinemaguard_v2/confusion_matrix.png'\n",
                "if os.path.exists(conf_matrix):\n",
                "    display(Image(conf_matrix))\n",
                "\n",
                "results_plot = '/content/runs/cinemaguard_v2/results.png'\n",
                "if os.path.exists(results_plot):\n",
                "    display(Image(results_plot))"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 6: Export to ONNX (Optimized for Raspberry Pi 4)"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "import shutil\n",
                "from ultralytics import YOLO\n",
                "\n",
                "best_pt = '/content/runs/cinemaguard_v2/weights/best.pt'\n",
                "best_model = YOLO(best_pt)\n",
                "\n",
                "# Export ONNX with optimization\n",
                "onnx_path = best_model.export(format='onnx', imgsz=640, simplify=True)\n",
                "print(f'Exported ONNX: {onnx_path}')\n",
                "\n",
                "# Copy to standard filename\n",
                "shutil.copyfile(onnx_path, '/content/cinemaguard_best.onnx')\n",
                "print('Ready: /content/cinemaguard_best.onnx')"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Step 7: Download `cinemaguard_best.onnx` to Your Computer"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "from google.colab import files\n",
                "\n",
                "print('Downloading cinemaguard_best.onnx...')\n",
                "files.download('/content/cinemaguard_best.onnx')"
            ]
        }
    ],
    "metadata": {
        "accelerator": "GPU",
        "colab": {
            "gpuType": "T4",
            "provenance": []
        },
        "language_info": {
            "name": "python"
        }
    },
    "nbformat": 4,
    "nbformat_minor": 0
}

with open("training/CinemaGuard_Colab_Training.ipynb", "w") as f:
    json.dump(notebook, f, indent=2)

print("Created training/CinemaGuard_Colab_Training.ipynb successfully!")
