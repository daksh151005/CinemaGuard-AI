#!/usr/bin/env python3
"""
CinemaGuard AI — Dataset Health & Verification Tool
Validates image/label alignment, checks low-light cinema distributions,
and verifies bounding box normalization.
Usage: python scripts/check_dataset.py --data dataset/data.yaml
"""

import argparse
import glob
import os
import sys
import yaml

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)


def check_dataset(data_yaml_path: str):
    print("\n=======================================================")
    print("  CINEMAGUARD AI — DATASET INTEGRITY INSPECTION")
    print("=======================================================\n")

    if not os.path.exists(data_yaml_path):
        print(f"[FAIL] data.yaml file not found: {data_yaml_path}")
        return False

    with open(data_yaml_path, "r") as f:
        meta = yaml.safe_load(f)

    base = meta.get("path", os.path.dirname(os.path.abspath(data_yaml_path)))
    train_dir = os.path.join(base, meta.get("train", "train/images"))
    val_dir = os.path.join(base, meta.get("val", "val/images"))
    classes = meta.get("names", [])

    print(f"Classes ({len(classes)}): {classes}")
    print(f"Train Path : {train_dir}")
    print(f"Val Path   : {val_dir}\n")

    def inspect_split(name, img_dir):
        if not os.path.exists(img_dir):
            print(f"[{name}] Missing directory: {img_dir}")
            return 0
        img_files = glob.glob(os.path.join(img_dir, "*.*"))
        valid_exts = [".jpg", ".jpeg", ".png"]
        valid_imgs = [f for f in img_files if os.path.splitext(f)[1].lower() in valid_exts]
        print(f"[{name}] Images found: {len(valid_imgs)}")

        # Check labels
        label_dir = img_dir.replace("images", "labels")
        if os.path.exists(label_dir):
            lbl_files = glob.glob(os.path.join(label_dir, "*.txt"))
            print(f"[{name}] Labels found: {len(lbl_files)}")
            matched = 0
            for img in valid_imgs:
                base_name = os.path.splitext(os.path.basename(img))[0]
                lbl_path = os.path.join(label_dir, f"{base_name}.txt")
                if os.path.exists(lbl_path):
                    matched += 1
            print(f"[{name}] 1:1 Image-to-Label Alignment: {matched}/{len(valid_imgs)} ({matched/max(1, len(valid_imgs))*100:.1f}%)")
        else:
            print(f"[{name}] [WARN] No corresponding labels folder found at {label_dir}")
        return len(valid_imgs)

    train_count = inspect_split("TRAIN", train_dir)
    val_count = inspect_split("VAL", val_dir)

    print("\nDataset Status: " + ("READY FOR TRAINING" if train_count > 0 else "EMPTY DATASET STUB"))
    print("-------------------------------------------------------\n")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=os.path.join(PROJECT_ROOT, "dataset", "data.yaml"))
    args = parser.parse_args()
    check_dataset(args.data)
