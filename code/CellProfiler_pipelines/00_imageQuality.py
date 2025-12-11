#!/usr/bin/env python
"""
Image Quality Correction Script for CellPainting Pipeline

This script performs background correction and quality control on CellPainting images.

Usage:
    conda activate cellpainting
    python imageQuality.py
    
    OR use the wrapper script:
    ./run_image_quality.sh
"""

import os
import numpy as np
import tifffile
from skimage import filters
from pathlib import Path
from tqdm import tqdm

PATH = Path(__file__).parent.parent
OUTPUT_DIR = PATH / "results"

# Updated to use FULL dataset (not test folder)
NFS_STORAGE_DIR = Path("/nfs/turbo/umms-prensnerturbo/scratch/11052025_CellPainting_round1_C.Valls_A375_A549/round1_20251105_101112")
INPUT_DIR = NFS_STORAGE_DIR / "round1"
# ROUND1_CORRECTED_DIR = OUTPUT_DIR / "round1_corrected" # test path
ROUND1_CORRECTED_DIR = NFS_STORAGE_DIR / "round1_corrected" # full path
QC_FILE = ROUND1_CORRECTED_DIR / "image_qc_metrics.csv"
CHANNELS_TO_PROCESS = ["C01", "C02", "C03", "C04", "C05"] # Skip C06 (Brightfield)

# Note: Your data has Areas linked to Channels (A01→C05, A02→C04, A03→C03, A04→C02, A05→C01)
# This script processes ALL channels - they will be merged by Field in merge_channels.ipynb

# Validate input directory exists
if not INPUT_DIR.exists():
    raise FileNotFoundError(f"Input directory does not exist: {INPUT_DIR}")

os.makedirs(ROUND1_CORRECTED_DIR, exist_ok=True)

# Prepare QC Log
with open(QC_FILE, "w") as qc:
    qc.write("Filename,Background_Level,Focus_Score,Percent_Saturation\n")

    files = sorted(INPUT_DIR.glob("*.tif"))
    print(f"Found {len(files)} images to preprocess.")

    processed_count = 0
    skipped_count = 0
    error_count = 0

    for fpath in tqdm(files, desc="Processing images"):
        fname = fpath.name
        
        # 1. Filter: Only process valid channels
        if not any(ch in fname for ch in CHANNELS_TO_PROCESS):
            skipped_count += 1
            continue
            
        try:
            img = tifffile.imread(fpath).astype(np.float32)
            
            # --- WAGNER ET AL. CORRECTION ---
            # "Background detection relies on good cell segmentation..." 
            # Strategy: Use Otsu threshold to roughly separate Foreground/Background
            thresh = filters.threshold_otsu(img)
            background_pixels = img[img < thresh]
            
            if len(background_pixels) == 0:
                # Fallback if image is totally full (rare)
                bg_sub_value = np.percentile(img, 25)
            else:
                # "The 25th percentile of background pixels was subtracted"
                bg_sub_value = np.percentile(background_pixels, 25)
            
            # Subtract and Clip
            img_corrected = img - bg_sub_value
            img_corrected[img_corrected < 0] = 0
            
            # --- QC METRICS (Seal et al. / Wagner et al.) ---
            # 1. Focus Score (Variance of Laplacian is a standard measure of blur)
            focus_score = np.var(filters.laplace(img_corrected))
            
            # 2. Saturation (Percent of pixels at max intensity of 16-bit image)
            sat_pixels = np.sum(img > 65500)
            percent_sat = (sat_pixels / img.size) * 100
            
            # Write QC
            qc.write(f"{fname},{bg_sub_value},{focus_score:.4f},{percent_sat:.4f}\n")
            
            # Save Corrected Image (Keep 16-bit for CellProfiler)
            output_path = ROUND1_CORRECTED_DIR / fname
            tifffile.imwrite(str(output_path), img_corrected.astype(np.uint16))
            
            processed_count += 1

        except Exception as e:
            error_count += 1
            print(f"Error processing {fname}: {e}")

print(f"\nPreprocessing complete!")
print(f"  Processed: {processed_count}")
print(f"  Skipped (wrong channel): {skipped_count}")
print(f"  Errors: {error_count}")
print(f"QC metrics saved to: {QC_FILE}")