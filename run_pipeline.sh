#!/bin/bash

# run_pipeline.sh
# Orchestrates the CellPainting analysis workflow
# Env: CellPainting

set -euo pipefail

# --- CONFIGURATION ---
# Hardcoded input path as per user context, can be overridden by env var
INPUT_DIR="${INPUT_DIR:-/nfs/turbo/umms-prensnerturbo/scratch/11052025_CellPainting_round1_C.Valls_A375_A549/test}"

# Determine project root relative to this script
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
# Assuming script is in project root, or if in code/, adjust. 
# User workspace seems to be root. Let's assume script is in root.
CODE_DIR="${SCRIPT_DIR}/code"
RESULTS_DIR="${SCRIPT_DIR}/results"
CORRECTED_DIR="${RESULTS_DIR}/round1_corrected"
SEGMENTED_DIR="${RESULTS_DIR}/segmented"

echo "============================================================"
echo "CellPainting Analysis Pipeline"
echo "============================================================"
echo "Input Directory:  $INPUT_DIR"
echo "Results Directory: $RESULTS_DIR"
echo "============================================================"

# --- ENVIRONMENT SETUP ---
# Activate Conda Environment 'CellPainting'
# Source conda.sh to enable 'conda activate' in script
if [ -n "${CONDA_EXE:-}" ]; then
    CONDA_BASE=$(dirname $(dirname "$CONDA_EXE"))
    if [ -f "${CONDA_BASE}/etc/profile.d/conda.sh" ]; then
        source "${CONDA_BASE}/etc/profile.d/conda.sh"
    fi
elif [ -f "$HOME/miniconda3/etc/profile.d/conda.sh" ]; then
    source "$HOME/miniconda3/etc/profile.d/conda.sh"
elif [ -f "$HOME/anaconda3/etc/profile.d/conda.sh" ]; then
    source "$HOME/anaconda3/etc/profile.d/conda.sh"
fi

echo "[INFO] Activating 'CellPainting' environment..."
set +u # conda activate can be sensitive to unbound variables
conda activate CellPainting || { echo "[ERROR] Failed to activate Conda environment 'CellPainting'"; exit 1; }
set -u

# --- STEP 1: Image Quality Correction ---
echo ""
echo "------------------------------------------------------------"
echo "STEP 1: Image Quality Correction"
echo "------------------------------------------------------------"
echo "Running imageQuality.py..."
python3 "${CODE_DIR}/imageQuality.py" \
    --input_dir "$INPUT_DIR" \
    --output_dir "$CORRECTED_DIR"

# --- STEP 2: Cell Segmentation ---
echo ""
echo "------------------------------------------------------------"
echo "STEP 2: Cell Segmentation"
echo "------------------------------------------------------------"
echo "Running segment_cells_cellpose.py..."
python3 "${CODE_DIR}/segment_cells_cellpose.py" \
    --input_dir "$CORRECTED_DIR" \
    --output_dir "$SEGMENTED_DIR"

echo ""
echo "============================================================"
echo "Pipeline Completed Successfully."
echo "Check results in: $RESULTS_DIR"
echo "============================================================"

