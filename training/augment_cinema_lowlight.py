"""
CinemaGuard AI — Theatre & Low-Light Dataset Augmentation
Generates specialized cinema hall low-light and infrared (NoIR) variants
of phone detection images to optimize YOLOv8 for dim theatre surveillance.
"""

import os
import shutil
import glob
import random
import cv2
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YOLO_DIR = os.path.join(PROJECT_ROOT, "training", "yolo_dataset")
TRAIN_IMG_DIR = os.path.join(YOLO_DIR, "images", "train")
TRAIN_LBL_DIR = os.path.join(YOLO_DIR, "labels", "train")


def simulate_theatre_lowlight(img: np.ndarray) -> np.ndarray:
    """
    Applies non-linear darkening, cinema screen contrast, and
    infrared (NoIR) spectral tone to simulate auditorium surveillance.
    """
    h, w = img.shape[:2]
    mode = random.choice(["dark_theatre", "ir_noir", "screen_glow", "heavy_dark"])

    # 1. Dark Theatre (Low ambient lighting)
    if mode == "dark_theatre":
        gamma = random.uniform(1.6, 2.3)
        inv_gamma = 1.0 / gamma
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).astype("uint8")
        out = cv2.LUT(img, lut)
        # Slight bluish/dim auditorium color cast
        out[:, :, 0] = np.clip(out[:, :, 0] * 1.1, 0, 255)
        out[:, :, 2] = np.clip(out[:, :, 2] * 0.85, 0, 255)
        return out

    # 2. Raspberry Pi Camera Module 3 NoIR under 850nm IR Illumination
    elif mode == "ir_noir":
        # Convert to monochrome with distinct NoIR tonal curve
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        # Gamma curve for IR reflectance
        gamma = random.uniform(1.2, 1.8)
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).astype("uint8")
        gray_lut = cv2.LUT(gray, lut)
        # NoIR cameras in low light with faint IR produce a desaturated purplish-grey
        noir = np.zeros_like(img)
        noir[:, :, 0] = np.clip(gray_lut * random.uniform(0.9, 1.05), 0, 255)
        noir[:, :, 1] = np.clip(gray_lut * random.uniform(0.85, 0.95), 0, 255)
        noir[:, :, 2] = np.clip(gray_lut * random.uniform(0.95, 1.1), 0, 255)
        return noir

    # 3. Screen Glow (Movie projector bouncing light onto audience)
    elif mode == "screen_glow":
        gamma = random.uniform(1.5, 2.0)
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).astype("uint8")
        dark = cv2.LUT(img, lut)

        # Gradient glow from top (where screen light comes from)
        y_grad = np.linspace(1.4, 0.6, h).reshape(h, 1, 1)
        glow = np.clip(dark.astype(np.float32) * y_grad, 0, 255).astype(np.uint8)
        return glow

    # 4. Heavy Dark / Shadow
    else:
        gamma = random.uniform(2.0, 2.6)
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).astype("uint8")
        dark = cv2.LUT(img, lut)
        # Minor Gaussian noise to simulate sensor noise in low light
        noise = np.random.normal(0, random.uniform(3, 7), dark.shape).astype(np.int16)
        out = np.clip(dark.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        return out


def main():
    print("=" * 65)
    print("  CINEMAGUARD AI — GENERATING THEATRE / LOW-LIGHT AUGMENTATIONS")
    print("=" * 65)

    img_files = sorted(glob.glob(os.path.join(TRAIN_IMG_DIR, "*.*")))
    # Filter to only base images (not previously augmented)
    base_imgs = [f for f in img_files if not os.path.basename(f).startswith("cinema_")]

    print(f"Found {len(base_imgs)} base training images.")
    augmented_count = 0

    for img_path in base_imgs:
        base_name = os.path.splitext(os.path.basename(img_path))[0]
        ext = os.path.splitext(img_path)[1]
        lbl_path = os.path.join(TRAIN_LBL_DIR, f"{base_name}.txt")

        if not os.path.exists(lbl_path):
            continue

        img = cv2.imread(img_path)
        if img is None:
            continue

        # Generate cinema low-light augmented image
        cinema_img = simulate_theatre_lowlight(img)

        # Save augmented image and copy label
        aug_img_name = f"cinema_{base_name}{ext}"
        aug_lbl_name = f"cinema_{base_name}.txt"

        aug_img_path = os.path.join(TRAIN_IMG_DIR, aug_img_name)
        aug_lbl_path = os.path.join(TRAIN_LBL_DIR, aug_lbl_name)

        cv2.imwrite(aug_img_path, cinema_img)
        shutil.copyfile(lbl_path, aug_lbl_path)
        augmented_count += 1

    print(f"Successfully generated {augmented_count} new cinema low-light training samples!")
    total_imgs = len(glob.glob(os.path.join(TRAIN_IMG_DIR, "*.*")))
    print(f"Total training images now: {total_imgs}")
    print("=" * 65)


if __name__ == "__main__":
    main()
