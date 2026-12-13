import os
import random
import glob
import cv2
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USER_UPLOADED_DIR = "/Users/dakshkumar/.gemini/antigravity/brain/3dc14266-2c75-4c77-8320-427317f40279/.user_uploaded"
DATASET_DIR = os.path.join(PROJECT_ROOT, "training", "rear_phone_boosted")

REF_IMAGES = {
    "ref1_row3_v": ("media_1793087681260_711c413e.png", (645, 323, 675, 376)),
    "ref2_row2_v": ("media_1793087687639_e790dc25.png", (411, 238, 452, 310)),
    "ref3_row2_h": ("media_1793087694213_abd92044.png", (402, 273, 474, 315)),
    "ref4_row2_h": ("media_1793087712246_a7a96894.png", (402, 273, 474, 315)),
    "ref5_row1_h": ("media_1793087721172_3547b6e5.png", (246, 385, 324, 432)),
}

for split in ["train", "val"]:
    os.makedirs(os.path.join(DATASET_DIR, "images", split), exist_ok=True)
    os.makedirs(os.path.join(DATASET_DIR, "labels", split), exist_ok=True)


def write_yolo(split, name, img, boxes):
    h, w = img.shape[:2]
    cv2.imwrite(os.path.join(DATASET_DIR, "images", split, f"{name}.jpg"), img)
    with open(os.path.join(DATASET_DIR, "labels", split, f"{name}.txt"), "w") as f:
        for (x1, y1, x2, y2) in boxes:
            xc = ((x1 + x2) / 2.0) / w
            yc = ((y1 + y2) / 2.0) / h
            bw = (x2 - x1) / float(w)
            bh = (y2 - y1) / float(h)
            f.write(f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n")


# 1. Boost real reference images
for ref_key, (fname, (x1, y1, x2, y2)) in REF_IMAGES.items():
    p = os.path.join(USER_UPLOADED_DIR, fname)
    img = cv2.imread(p)
    if img is None:
        continue

    # Save original in train & val
    write_yolo("train", f"orig_{ref_key}", img, [(x1, y1, x2, y2)])
    write_yolo("val", f"val_{ref_key}", img, [(x1, y1, x2, y2)])

    # Generate 15 variations: slight lighting, small shifts, CLAHE
    for v in range(15):
        aug = img.copy()
        alpha = random.uniform(0.85, 1.20)
        beta = random.uniform(-15, 15)
        aug = np.clip(aug.astype(np.float32) * alpha + beta, 0, 255).astype(np.uint8)

        if random.random() < 0.4:
            aug[:, :, 0] = np.clip(aug[:, :, 0] * random.uniform(0.9, 1.1), 0, 255)
            aug[:, :, 2] = np.clip(aug[:, :, 2] * random.uniform(0.9, 1.1), 0, 255)

        if random.random() < 0.3:
            aug = cv2.GaussianBlur(aug, (3, 3), 0.5)

        write_yolo("train", f"aug_{ref_key}_{v}", aug, [(x1, y1, x2, y2)])

# 2. Add negative background images (empty room, chairs, desks)
neg_files = sorted(glob.glob(os.path.join(USER_UPLOADED_DIR, "media_17906*.png")))
for idx, p in enumerate(neg_files):
    img = cv2.imread(p)
    if img is None:
        continue
    split = "val" if idx % 3 == 0 else "train"
    write_yolo(split, f"neg_real_{idx}", img, [])
    for v in range(4):
        alpha = random.uniform(0.8, 1.2)
        aug_neg = np.clip(img.astype(np.float32) * alpha, 0, 255).astype(np.uint8)
        write_yolo("train", f"neg_real_{idx}_v{v}", aug_neg, [])

# Also copy 60 synthetic data from rear_phone_dataset
for p in sorted(glob.glob("training/rear_phone_dataset/images/train/synth_*.jpg"))[:60]:
    stem = os.path.splitext(os.path.basename(p))[0]
    img = cv2.imread(p)
    lbl_p = f"training/rear_phone_dataset/labels/train/{stem}.txt"
    if os.path.exists(lbl_p) and img is not None:
        cv2.imwrite(os.path.join(DATASET_DIR, "images", "train", f"{stem}.jpg"), img)
        with open(lbl_p, "r") as f_in, open(os.path.join(DATASET_DIR, "labels", "train", f"{stem}.txt"), "w") as f_out:
            f_out.write(f_in.read())

data_yaml = (
    f"path: {DATASET_DIR}\n"
    f"train: images/train\n"
    f"val: images/val\n\n"
    f"nc: 1\n"
    f"names: ['cell phone']\n"
)
with open(os.path.join(DATASET_DIR, "data.yaml"), "w") as f:
    f.write(data_yaml)

print("Boosted dataset created successfully!")
