#!/usr/bin/env python3
"""
run_cellprofiler_headless.py

Run CellProfiler pipeline in headless mode (no GUI) on the server.

PIPELINE REQUIREMENTS:
The cellpainting_valls_v3.cppipe pipeline expects:
  1. Images with channels 01-05: DNA, ER, RNA, AGP, Mito
  2. Channel 99: Cellpose masks (CellMask_Image)
  3. File naming pattern: *_<Well>_*F<Site>*C<Channel>
     Example: image_A01_F001_C01.tif
       - Well: A01 to P99
       - Site (Field): F001, F002, etc.
       - Channel: C01-C05, C99

The pipeline will RECURSIVELY search the input directory for all matching images.

Usage:
    python run_cellprofiler_headless.py --input /path/to/data/root --output /path/to/output
    python run_cellprofiler_headless.py --help
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from collections import defaultdict


def validate_input_directory(input_dirs: list, verbose: bool = True) -> dict:
    """
    Validate that the input directories contain expected image files.
    
    Args:
        input_dirs: List of directories to validate
        verbose: Print validation results
        
    Returns:
        Dictionary with validation results
    """
    if isinstance(input_dirs, (str, Path)):
        input_dirs = [input_dirs]
    
    input_paths = [Path(d) for d in input_dirs]
    
    # Pattern to match expected files: *_<Well>_*F<Site>*C<Channel>
    pattern = re.compile(r'.*_([A-P]\d{2}).*?F(\d+).*?C(\d{2})', re.IGNORECASE)
    
    channels_found = defaultdict(int)
    wells_found = set()
    sites_found = set()
    total_files = 0
    
    # Search recursively for image files in all input directories
    for input_path in input_paths:
        for ext in ['.tif', '.tiff', '.png', '.jpg', '.jpeg']:
            for img_file in input_path.rglob(f'*{ext}'):
                match = pattern.match(img_file.name)
                if match:
                    total_files += 1
                    well, site, channel = match.groups()
                    channels_found[channel] += 1
                    wells_found.add(well)
                    sites_found.add(site)
    
    # Expected channels
    expected_channels = ['01', '02', '03', '04', '05', '99']
    channel_names = {
        '01': 'DNA', '02': 'ER', '03': 'RNA',
        '04': 'AGP', '05': 'Mito', '99': 'Cellpose Masks'
    }
    
    results = {
        'total_files': total_files,
        'channels_found': dict(channels_found),
        'wells_found': sorted(wells_found),
        'sites_found': sorted(sites_found),
        'missing_channels': [ch for ch in expected_channels if ch not in channels_found],
        'valid': total_files > 0 and all(ch in channels_found for ch in expected_channels)
    }
    
    if verbose:
        print("\n" + "=" * 60)
        print("INPUT DIRECTORY VALIDATION")
        print("=" * 60)
        print(f"Directories ({len(input_paths)}):")
        for d in input_paths:
            print(f"  - {d}")
        print(f"Total matching files: {total_files}")
        print(f"\nChannels found:")
        for ch in expected_channels:
            count = channels_found.get(ch, 0)
            name = channel_names.get(ch, 'Unknown')
            status = "✓" if count > 0 else "✗ MISSING"
            print(f"  C{ch} ({name:15s}): {count:4d} files {status}")
        
        print(f"\nWells found: {len(wells_found)} ({', '.join(sorted(wells_found)[:5])}" + 
              (f", ... (+{len(wells_found)-5} more)" if len(wells_found) > 5 else "") + ")")
        print(f"Sites found: {len(sites_found)} ({', '.join(sorted(sites_found)[:5])}" + 
              (f", ... (+{len(sites_found)-5} more)" if len(sites_found) > 5 else "") + ")")
        
        if results['missing_channels']:
            print(f"\n⚠ WARNING: Missing required channels: {', '.join(['C' + ch for ch in results['missing_channels']])}")
        
        if not results['valid']:
            print("\n✗ VALIDATION FAILED: Missing required files")
        else:
            print("\n✓ VALIDATION PASSED")
        print("=" * 60 + "\n")
    
    return results


def run_cellprofiler(
    pipeline_file: str,
    input_dirs: list,
    output_dir: str,
    log_level: str = "INFO",
    num_workers: int = 1,
    additional_args: list = None
) -> int:
    """
    Run CellProfiler in headless mode.
    
    Args:
        pipeline_file: Path to the .cppipe file
        input_dirs: List of directories containing input images (can search multiple dirs)
        output_dir: Directory for output files
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
        additional_args: Additional CellProfiler arguments
        
    Returns:
        Exit code from CellProfiler
    """
    # Validate inputs
    if not os.path.isfile(pipeline_file):
        print(f"[ERROR] Pipeline file not found: {pipeline_file}", file=sys.stderr)
        return 1
    
    for input_dir in input_dirs:
        if not os.path.isdir(input_dir):
            print(f"[ERROR] Input directory not found: {input_dir}", file=sys.stderr)
            return 1
    
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    # Build command
    # CellProfiler accepts multiple -i flags for multiple input directories
    cmd = [
        "cellprofiler",
        "-c",  # Run headless
        "-r",  # Run the pipeline
        "-p", pipeline_file,
    ]
    
    # Add all input directories
    for input_dir in input_dirs:
        cmd.extend(["-i", input_dir])
    
    cmd.extend([
        "-o", output_dir,
        f"--log-level={log_level}"
    ])
    
    # Add parallel processing if workers > 1
    if num_workers > 1:
        cmd.extend(["-n", str(num_workers)])
    
    # Add any additional arguments
    if additional_args:
        cmd.extend(additional_args)
    
    # Print configuration
    print("=" * 60)
    print("CellProfiler Headless Execution (Python)")
    print("=" * 60)
    print(f"Pipeline:  {pipeline_file}")
    print(f"Input directories ({len(input_dirs)}):")
    for i, input_dir in enumerate(input_dirs, 1):
        print(f"  {i}. {input_dir}")
    print(f"Output:    {output_dir}")
    print(f"Log Level: {log_level}")
    print(f"Workers:   {num_workers}" + (" (parallel processing)" if num_workers > 1 else ""))
    print("=" * 60)
    print(f"\nCommand: {' '.join(cmd)}\n")
    
    # Run CellProfiler
    try:
        result = subprocess.run(cmd, check=False)
        
        if result.returncode == 0:
            print("\n" + "=" * 60)
            print("[SUCCESS] Pipeline completed successfully!")
            print(f"Results saved to: {output_dir}")
            print("=" * 60)
        else:
            print("\n" + "=" * 60)
            print(f"[ERROR] Pipeline failed with exit code {result.returncode}")
            print("=" * 60)
        
        return result.returncode
        
    except FileNotFoundError:
        print("[ERROR] CellProfiler not found. Make sure it's installed and in your PATH", file=sys.stderr)
        print("        Try: conda install -c conda-forge cellprofiler", file=sys.stderr)
        return 127
    except Exception as e:
        print(f"[ERROR] Unexpected error: {e}", file=sys.stderr)
        return 1


def main():
    """Main entry point."""
    script_dir = Path(__file__).parent.absolute()
    project_root = script_dir.parent.parent
    
    # Default values
    default_pipeline = script_dir / "cellpainting_valls_v3.cppipe"
    default_input = "/nfs/turbo/umms-prensnerturbo/scratch/11052025_CellPainting_round1_C.Valls_A375_A549/test"
    default_output = project_root / "results" / "cellprofiler_output"
    
    parser = argparse.ArgumentParser(
        description="""Run CellProfiler pipeline in headless mode.
        
Pipeline expects:
  - Channels 01-05: DNA, ER, RNA, AGP, Mito
  - Channel 99: Cellpose masks
  - Naming: *_<Well>_*F<Site>*C<Channel> (e.g., image_A01_F001_C01.tif)
  - Input directory is searched RECURSIVELY
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Single directory (all files in one place)
  python %(prog)s -i /data/cellpainting/round1 -o /results/output
  
  # Multiple directories (images and masks separate)
  python %(prog)s -i /data/round1_corrected /data/round1_segmented -o /results/output
  
  # With custom pipeline
  python %(prog)s -p custom.cppipe -i /data/corrected /data/masks -o /results/output
  
  # With debug logging
  python %(prog)s -i /data/corrected /data/masks -o /results/output --log-level DEBUG

Expected folder structure (example):
  Option 1 - All in one directory:
    /data/cellpainting/round1/
      ├── corrected_A01_F001_C01.tif  (DNA)
      ├── corrected_A01_F001_C99.tif  (Cellpose mask)
      └── ...
  
  Option 2 - Separate directories (RECOMMENDED):
    /data/round1_corrected/
      ├── corrected_A01_F001_C01.tif  (DNA, channels 01-05)
      └── ...
    /data/round1_segmented/
      ├── corrected_A01_F001_C99.tif  (Cellpose masks, channel 99)
      └── ...
        """
    )
    
    parser.add_argument(
        "-p", "--pipeline",
        default=str(default_pipeline),
        help=f"Pipeline file (.cppipe) (default: {default_pipeline.name})"
    )
    
    parser.add_argument(
        "-i", "--input",
        required=True,
        nargs="+",
        help="Input directory(ies) to search recursively. "
             "Can specify multiple directories if images and masks are in separate folders "
             "(e.g., -i /data/round1_corrected /data/round1_segmented)"
    )
    
    parser.add_argument(
        "-o", "--output",
        default=str(default_output),
        help=f"Output directory for results (default: {default_output})"
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="CellProfiler logging level (default: INFO)"
    )
    
    parser.add_argument(
        "--cpargs",
        nargs=argparse.REMAINDER,
        help="Additional arguments to pass to CellProfiler"
    )
    
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Skip input directory validation check"
    )
    
    parser.add_argument(
        "-n", "--workers",
        type=int,
        default=1,
        help="Number of parallel workers (default: 1). Use 4-8 for faster processing on multi-core systems."
    )
    
    args = parser.parse_args()
    
    # Validate input directory first
    if not args.skip_validation:
        validation = validate_input_directory(args.input, verbose=True)
        if not validation['valid']:
            print("\n[ERROR] Input directory validation failed!", file=sys.stderr)
            print("        Make sure your files follow the naming pattern:", file=sys.stderr)
            print("        *_<Well>_*F<Site>*C<Channel> (e.g., image_A01_F001_C01.tif)", file=sys.stderr)
            print("\n        Use --skip-validation to bypass this check.", file=sys.stderr)
            sys.exit(1)
    
    # Run CellProfiler
    exit_code = run_cellprofiler(
        pipeline_file=args.pipeline,
        input_dirs=args.input,
        output_dir=args.output,
        log_level=args.log_level,
        num_workers=args.workers,
        additional_args=args.cpargs
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

