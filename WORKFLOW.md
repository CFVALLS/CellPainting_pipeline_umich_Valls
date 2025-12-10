# CellPainting Multi-Channel Segmentation Workflow

## Data Structure Understanding

Your CellPainting data has a **unique experimental design** where Areas and Channels are linked:

```
Area → Channel mapping:
- A01 → C05
- A02 → C04  
- A03 → C03
- A04 → C02
- A05 → C01
```

This means:
- Each **Field** (F001, F002, etc.) is imaged 5 times
- Each Area captures a DIFFERENT single channel
- To get all 5 channels, we must combine Areas from the same Field

## Complete Workflow

### Step 1: Background Correction (imageQuality.py)

**IMPORTANT**: Update the input directory to use the FULL dataset!

```bash
cd /home/cfvall/data/projects/cellPainting_24112025/code

# The script now points to the full dataset:
# /nfs/turbo/umms-prensnerturbo/scratch/11052025_CellPainting_round1_C.Valls_A375_A549/round1_20251105_101112/round1

python imageQuality.py
```

This will:
- Process ALL channels (C01-C05) from ALL fields
- Apply background correction using Otsu thresholding
- Save to `results/round1_corrected/`
- Generate QC metrics

### Step 2: Merge Channels (merge_channels.ipynb)

Run the notebook `code/merge_channels.ipynb`

This will:
- Group images by **Field only** (ignoring Area)
- Combine the 5 Areas (each with different channel) into one 5-channel image
- Save to `results/round1_merged/`

**Example**:
```
Input files for Field F001:
- round1_B02_T0001F001L01A01Z01C05.tif  → Channel 5
- round1_B02_T0001F001L01A02Z01C04.tif  → Channel 4
- round1_B02_T0001F001L01A03Z01C03.tif  → Channel 3
- round1_B02_T0001F001L01A04Z01C02.tif  → Channel 2
- round1_B02_T0001F001L01A05Z01C01.tif  → Channel 1

Output:
- round1_B02_T0001F001L01Z01_merged.tif  → 5-channel image (H, W, 5)
```

### Step 3: Segment Cells (segment_merged.ipynb)

Run the notebook `code/segment_merged.ipynb`

Configure which channels to use for segmentation:
```python
first_channel = 0    # C01 (DAPI/nucleus)
second_channel = 1   # C02 (cytoplasm/membrane)
third_channel = None # Optional third channel
```

This will:
- Load merged 5-channel images
- Select specified channels for Cellpose-SAM
- Segment cells using multi-channel information
- Save masks to `results/round1_segmented/`

## Channel Identification

**TODO**: Identify what each channel represents in YOUR experiment:

- **C01** = ? (e.g., DAPI, Hoechst, nucleus stain)
- **C02** = ? (e.g., Phalloidin, cytoplasm/actin)
- **C03** = ?
- **C04** = ?
- **C05** = ?

Update the channel selection in `segment_merged.ipynb` accordingly.

## Verification Steps

After each step, verify:

1. **After imageQuality.py**:
   ```bash
   ls results/round1_corrected/*.tif | wc -l
   # Should see many files (one per channel per field)
   ```

2. **After merge_channels.ipynb**:
   ```bash
   ls results/round1_merged/*.tif | wc -l
   # Should see ~1/5 the number (one per field)
   ```

3. **Check merged file shape**:
   ```python
   import tifffile
   img = tifffile.imread("results/round1_merged/round1_B02_T0001F001L01Z01_merged.tif")
   print(img.shape)  # Should be (1998, 1998, 5)
   ```

## Troubleshooting

- **Only 1 channel per merged file**: Make sure imageQuality.py processed the FULL dataset
- **Missing channels**: Check if all C01-C05 exist in `round1_corrected/`
- **Shape errors in segmentation**: Verify merged files have shape (H, W, 5)

## Notes

- The merging logic groups by Field (F###L##Z##) and ignores Area (A##)
- All 5 Areas from the same Field are combined into one multi-channel image
- Segmentation uses Cellpose-SAM which works best with 2-3 channels


