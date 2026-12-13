"""
CinemaGuard AI — Rear-Phone Detection Dataset Generator
Builds a specialized dataset focused strictly on smartphones held from the rear
in recording postures (portrait and landscape) at 2-5m auditorium distances.
Includes realistic synthetic augmentations and negative background samples
(empty chairs, desks, people sitting) to eliminate false positives.
"""

import os
import random
import glob
import cv2
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USER_UPLOADED_DIR = "/Users/dakshkumar/.gemini/antigravity/brain/3dc14266-2c75-4c77-8320-427317f40279/.user_uploaded"
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "training", "rear_phone_dataset")

# Ground truth boxes for the 5 reference images (x1, y1, x2, y2)
REF_IMAGES = {
    "ref1_row3_v": ("media_1793087681260_711c413e.png", (645, 323, 675, 376)),
    "ref2_row2_v": ("media_1793087687639_e790dc25.png", (411, 238, 452, 310)),
    "ref3_row2_h": ("media_1793087694213_abd92044.png", (402, 273, 474, 315)),
    "ref4_row2_h": ("media_1793087712246_a7a96894.png", (402, 273, 474, 315)),
    "ref5_row1_h": ("media_1793087721172_3547b6e5.png", (246, 385, 324, 432)),
}


def make_dirs():
    for split in ["train", "val"]:
        os.makedirs(os.path.join(OUTPUT_DIR, "images", split), exist_ok=True)
        os.makedirs(os.path.join(OUTPUT_DIR, "labels", split), exist_ok=True)


def extract_cutouts():
    cutouts = []
    inpainted_bgs = []

    for name, (fname, (x1, y1, x2, y2)) in REF_IMAGES.items():
        img_path = os.path.join(USER_UPLOADED_DIR, fname)
        img = cv2.imread(img_path)
        if img is None:
            continue
        h, w = img.shape[:2]

        # 1. Extract phone crop with slight margin for fingers
        pad = 3
        cx1 = max(0, x1 - pad)
        cy1 = max(0, y1 - pad)
        cx2 = min(w, x2 + pad)
        cy2 = min(h, y2 + pad)
        crop = img[cy1:cy2, cx1:cx2].copy()

        # Create soft alpha mask for seamless blending
        ch, cw = crop.shape[:2]
        mask = np.ones((ch, cw), dtype=np.float32)
        # feather 2 pixels
        cv2.rectangle(mask, (0, 0), (cw - 1, ch - 1), 0.5, 1)
        mask = cv2.GaussianBlur(mask, (3, 3), 0)
        cutouts.append((name, crop, mask, (x2 - x1, y2 - y1)))

        # 2. Inpaint phone area to make pristine negative background
        inpaint_mask = np.zeros((h, w), dtype=np.uint8)
        inpaint_mask[max(0, y1 - 4):min(h, y2 + 4), max(0, x1 - 4):min(w, x2 + 4)] = 255
        bg = cv2.inpaint(img, inpaint_mask, 7, cv2.INPAINT_TELEA)
        inpainted_bgs.append((name, bg))

    return cutouts, inpainted_bgs


def augment_crop(crop, mask, scale_factor, angle_deg, flip_h):
    ch, cw = crop.shape[:2]
    new_w = max(16, int(round(cw * scale_factor)))
    new_h = max(16, int(round(ch * scale_factor)))

    resized_crop = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    resized_mask = cv2.resize(mask, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    if flip_h:
        resized_crop = cv2.flip(resized_crop, 1)
        resized_mask = cv2.flip(resized_mask, 1)

    if abs(angle_deg) > 0.5:
        M = cv2.getRotationMatrix2D((new_w / 2.0, new_h / 2.0), angle_deg, 1.0)
        cos = np.abs(M[0, 0])
        sin = np.abs(M[0, 1])
        nw = int((new_h * sin) + (new_w * cos))
        nh = int((new_h * cos) + (new_w * sin))
        M[0, 2] += (nw / 2) - new_w / 2
        M[1, 2] += (nh / 2) - new_h / 2
        resized_crop = cv2.warpAffine(resized_crop, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        resized_mask = cv2.warpAffine(resized_mask, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    # Color jitter
    brightness = random.uniform(0.75, 1.25)
    contrast = random.uniform(0.80, 1.20)
    jittered = np.clip(resized_crop.astype(np.float32) * contrast * brightness, 0, 255).astype(np.uint8)

    # Occasional slight blur
    if random.random() < 0.35:
        jittered = cv2.GaussianBlur(jittered, (3, 3), 0.5)

    return jittered, resized_mask


def paste_cutout(bg, crop, mask, target_x, target_y):
    bg_out = bg.copy()
    bh, bw = bg_out.shape[:2]
    ch, cw = crop.shape[:2]

    x1 = target_x
    y1 = target_y
    x2 = x1 + cw
    y2 = y1 + ch

    if x1 < 0 or y1 < 0 or x2 > bw or y2 > bh:
        return None, None

    roi = bg_out[y1:y2, x1:x2]
    m_3d = np.repeat(mask[:, :, np.newaxis], 3, axis=2)
    blended = (crop.astype(np.float32) * m_3d + roi.astype(np.float32) * (1.0 - m_3d)).astype(np.uint8)
    bg_out[y1:y2, x1:x2] = blended

    return bg_out, (x1, y1, x2, y2)


def save_sample(split, img_name, img, boxes):
    img_path = os.path.join(OUTPUT_DIR, "images", split, f"{img_name}.jpg")
    lbl_path = os.path.join(OUTPUT_DIR, "labels", split, f"{img_name}.txt")

    cv2.imwrite(img_path, img)

    h, w = img.shape[:2]
    with open(lbl_path, "w") as f:
        for (x1, y1, x2, y2) in boxes:
            xc = ((x1 + x2) / 2.0) / w
            yc = ((y1 + y2) / 2.0) / h
            bw = (x2 - x1) / float(w)
            bh = (y2 - y1) / float(h)
            f.write(f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}\n")


def generate_dataset():
    make_dirs()
    random.seed(42)
    np.random.seed(42)

    cutouts, inpainted_bgs = extract_cutouts()
    print(f"Extracted {len(cutouts)} phone cutouts and {len(inpainted_bgs)} clean backgrounds.")

    # Collect additional Pi camera background frames
    pi_bg_files = glob.glob("/tmp/pi_bg_frames/*.jpg")
    pi_bgs = [cv2.imread(f) for f in pi_bg_files if cv2.imread(f) is not None]
    print(f"Loaded {len(pi_bgs)} live Pi background frames.")

    all_bgs = [bg for _, bg in inpainted_bgs] + [cv2.resize(b, (1024, 768)) for b in pi_bgs]

    # 1. Add the 5 original reference images directly
    ref_keys = list(REF_IMAGES.keys())
    for idx, (name, (fname, box)) in enumerate(REF_IMAGES.items()):
        img_path = os.path.join(USER_UPLOADED_DIR, fname)
        img = cv2.imread(img_path)
        # Put 2 in val (one vertical, one horizontal), rest in train
        split = "val" if idx in [1, 3] else "train"
        save_sample(split, f"real_{name}", img, [box])

    # 2. Add Negative Background Samples (Empty label files)
    # A) Pristine inpainted backgrounds (empty desks, seated people with no phones)
    for idx, (name, bg) in enumerate(inpainted_bgs):
        split = "val" if idx == 1 else "train"
        save_sample(split, f"neg_inpaint_{name}", bg, [])

    # B) Pi camera background frames (live classroom)
    for idx, pbg in enumerate(pi_bgs):
        pbg_res = cv2.resize(pbg, (1024, 768))
        split = "val" if idx == 0 else "train"
        save_sample(split, f"neg_pi_bg_{idx}", pbg_res, [])

    # C) Negative crops of desks and chairs with brightness/contrast variations
    for idx in range(25):
        bg = random.choice(all_bgs)
        bh, bw = bg.shape[:2]
        # Crop a desk or chair region
        ch = random.randint(int(bh * 0.25), int(bh * 0.5))
        cw = random.randint(int(bw * 0.3), int(bw * 0.6))
        cx = random.randint(0, bw - cw)
        cy = random.randint(int(bh * 0.3), bh - ch)
        crop_neg = bg[cy:cy + ch, cx:cx + cw]
        crop_res = cv2.resize(crop_neg, (640, 640))
        # Add slight lighting shift
        shift = random.uniform(0.8, 1.2)
        crop_res = np.clip(crop_res.astype(np.float32) * shift, 0, 255).astype(np.uint8)
        split = "val" if idx < 4 else "train"
        save_sample(split, f"neg_crop_desk_{idx}", crop_res, [])

    # 3. Generate Augmented Positive Rear-Phone Samples (~200 samples)
    target_pos_count = 220
    for i in range(target_pos_count):
        c_name, crop, mask, orig_dims = random.choice(cutouts)
        bg = random.choice(all_bgs)
        bh, bw = bg.shape[:2]

        # Vary scale between 0.6x (row 4-5) and 1.35x (row 1)
        scale = random.uniform(0.60, 1.35)
        angle = random.uniform(-14.0, 14.0)
        flip_h = random.choice([True, False])

        aug_crop, aug_mask = augment_crop(crop, mask, scale, angle, flip_h)
        ach, acw = aug_crop.shape[:2]

        # Plausible recording zones: middle rows (y between 0.28 and 0.58 of frame)
        min_y = int(bh * 0.28)
        max_y = min(bh - ach - 10, int(bh * 0.58))
        min_x = int(bw * 0.15)
        max_x = min(bw - acw - 10, int(bw * 0.85))

        if min_y >= max_y or min_x >= max_x:
            continue

        tgt_x = random.randint(min_x, max_x)
        tgt_y = random.randint(min_y, max_y)

        blended_img, box = paste_cutout(bg, aug_crop, aug_mask, tgt_x, tgt_y)
        if blended_img is None:
            continue

        split = "val" if (i % 7 == 0) else "train"
        save_sample(split, f"synth_rear_phone_{i:04d}", blended_img, [box])

    # 4. Write data.yaml
    yaml_content = f"""path: {OUTPUT_DIR}
train: images/train
val: images/val

nc: 1
names: ['cell phone']
"""
    with open(os.path.join(OUTPUT_DIR, "data.yaml"), "w") as f:
        f.write(yaml_content)

    train_imgs = glob.glob(os.path.join(OUTPUT_DIR, "images", "train", "*.jpg"))
    val_imgs = glob.glob(os.path.join(OUTPUT_DIR, "images", "val", "*.jpg"))
    train_lbls = glob.glob(os.path.join(OUTPUT_DIR, "labels", "train", "*.txt"))
    val_lbls = glob.glob(os.path.join(OUTPUT_DIR, "labels", "val", "*.txt"))

    pos_train = sum(1 for p in train_lbls if os.path.getsize(p) > 0)
    neg_train = sum(1 for p in train_lbls if os.path.getsize(p) == 0)
    pos_val = sum(1 for p in val_lbls if os.path.getsize(p) > 0)
    neg_val = sum(1 for p in val_lbls if os.path.getsize(p) == 0)

    print(f"Dataset generated successfully at: {OUTPUT_DIR}")
    print(f"Train: {len(train_imgs)} images (Positive={pos_train}, Negative={neg_train})")
    print(f"Val:   {len(val_imgs)} images (Positive={pos_val}, Negative={neg_val})")


if __name__ == "__main__":
    generate_dataset()
