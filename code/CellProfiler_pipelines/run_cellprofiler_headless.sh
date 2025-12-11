#!/bin/bash
#
# run_cellprofiler_headless.sh
# Run CellProfiler pipeline in headless mode (no GUI) on the server
#
# This pipeline expects a folder structure with:
#   - Images with channels 01-05 (DNA, ER, RNA, AGP, Mito)
#   - Channel 99: Cellpose masks (CellMask_Image)
#   - File naming: *_<Well>_*F<Site>*C<Channel>.tif
#     Example: image_A01_F001_C01.tif (Well A01, Site 1, Channel 1)
#
# The pipeline will RECURSIVELY search the input directories for all images.
# You can specify multiple directories if images and masks are in separate folders.
#
# Usage:
#   ./run_cellprofiler_headless.sh [options]
#
# Options:
#   -i, --input DIR [DIR2 ...]  Input directories to search recursively
#   -o, --output DIR            Output directory for results
#   -p, --pipeline FILE         Pipeline file (default: cellpainting_valls_v3.cppipe)
#   -n, --workers NUM           Number of parallel workers (default: 1)
#   -h, --help                  Show this help message
#

set -euo pipefail

# --- DEFAULT CONFIGURATION ---
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PIPELINE_FILE="${SCRIPT_DIR}/cellpainting_valls_v3.cppipe"
PROJECT_ROOT="$(dirname $(dirname "$SCRIPT_DIR"))"

# Default paths - modify these as needed
DEFAULT_INPUT_DIR1="${DEFAULT_INPUT_DIR1:-/nfs/turbo/umms-prensnerturbo/scratch/11052025_CellPainting_round1_C.Valls_A375_A549/test}"
OUTPUT_DIR="${OUTPUT_DIR:-${PROJECT_ROOT}/results/cellprofiler_output}"
INPUT_DIRS=()
NUM_WORKERS=1

# --- PARSE COMMAND LINE ARGUMENTS ---
while [[ $# -gt 0 ]]; do
    case $1 in
        -i|--input)
            shift
            # Collect all input directories until we hit another flag or run out of args
            while [[ $# -gt 0 && ! "$1" =~ ^- ]]; do
                INPUT_DIRS+=("$1")
                shift
            done
            ;;
        -o|--output)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        -p|--pipeline)
            PIPELINE_FILE="$2"
            shift 2
            ;;
        -n|--workers)
            NUM_WORKERS="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [options]"
            echo ""
            echo "This pipeline expects images with naming: *_<Well>_*F<Site>*C<Channel>"
            echo "  Channels 01-05: DNA, ER, RNA, AGP, Mito"
            echo "  Channel 99: Cellpose masks"
            echo ""
            echo "Options:"
            echo "  -i, --input DIR [DIR2 ...]  Input directories (searched recursively)"
            echo "                              Can specify multiple if images/masks are separate"
            echo "  -o, --output DIR            Output directory for results"
            echo "  -p, --pipeline FILE         Pipeline file (default: cellpainting_valls_v3.cppipe)"
            echo "  -n, --workers NUM           Number of parallel workers (default: 1)"
            echo "                              Recommended: 4-8 for multi-core systems"
            echo "  -h, --help                  Show this help message"
            echo ""
            echo "Examples:"
            echo "  # Single directory (all files together)"
            echo "  $0 -i /data/cellpainting/round1 -o /results/output"
            echo ""
            echo "  # Multiple directories (images and masks separate)"
            echo "  $0 -i /data/round1_corrected /data/round1_segmented -o /results/output"
            echo ""
            echo "Expected folder structure:"
            echo "  Separate directories (RECOMMENDED):"
            echo "    /data/round1_corrected/"
            echo "      ├── corrected_A01_F001_C01.tif  (DNA, channels 01-05)"
            echo "      └── ..."
            echo "    /data/round1_segmented/"
            echo "      ├── corrected_A01_F001_C99.tif  (Cellpose masks, channel 99)"
            echo "      └── ..."
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use -h or --help for usage information"
            exit 1
            ;;
    esac
done

# Use default if no input directories specified
if [ ${#INPUT_DIRS[@]} -eq 0 ]; then
    INPUT_DIRS=("$DEFAULT_INPUT_DIR1")
fi

# --- VALIDATE INPUTS ---
if [ ! -f "$PIPELINE_FILE" ]; then
    echo "[ERROR] Pipeline file not found: $PIPELINE_FILE"
    exit 1
fi

for INPUT_DIR in "${INPUT_DIRS[@]}"; do
    if [ ! -d "$INPUT_DIR" ]; then
        echo "[ERROR] Input directory not found: $INPUT_DIR"
        exit 1
    fi
done

# Create output directory if it doesn't exist
mkdir -p "$OUTPUT_DIR"

# --- ENVIRONMENT SETUP ---
# Try to activate CellPainting conda environment if available
if command -v conda &> /dev/null; then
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
    
    # Try to activate CellPainting environment (optional)
    if conda env list | grep -q "CellPainting"; then
        echo "[INFO] Activating 'CellPainting' conda environment..."
        set +u
        conda activate CellPainting || echo "[WARNING] Could not activate CellPainting environment"
        set -u
    fi
fi

# --- PRINT CONFIGURATION ---
echo "============================================================"
echo "CellProfiler Headless Execution"
echo "============================================================"
echo "Pipeline:  $PIPELINE_FILE"
echo "Input directories (${#INPUT_DIRS[@]}):"
for i in "${!INPUT_DIRS[@]}"; do
    echo "  $((i+1)). ${INPUT_DIRS[$i]}"
done
echo "Output:    $OUTPUT_DIR"
echo "Workers:   $NUM_WORKERS"
if [ "$NUM_WORKERS" -gt 1 ]; then
    echo "           (parallel processing enabled)"
fi
echo "============================================================"

# --- RUN CELLPROFILER HEADLESS ---
echo "[INFO] Starting CellProfiler in headless mode..."
echo ""

# Build the command with multiple -i flags
CMD="cellprofiler -c -r -p \"$PIPELINE_FILE\""

# Add all input directories
for INPUT_DIR in "${INPUT_DIRS[@]}"; do
    CMD="$CMD -i \"$INPUT_DIR\""
done

# Add output directory and log level
CMD="$CMD -o \"$OUTPUT_DIR\" --log-level=INFO"

# Add parallel workers if specified
if [ "$NUM_WORKERS" -gt 1 ]; then
    CMD="$CMD -n $NUM_WORKERS"
fi

# Execute the command
eval $CMD

# Check exit status
if [ $? -eq 0 ]; then
    echo ""
    echo "============================================================"
    echo "[SUCCESS] Pipeline completed successfully!"
    echo "Results saved to: $OUTPUT_DIR"
    echo "============================================================"
else
    echo ""
    echo "============================================================"
    echo "[ERROR] Pipeline failed with exit code $?"
    echo "============================================================"
    exit 1
fi

