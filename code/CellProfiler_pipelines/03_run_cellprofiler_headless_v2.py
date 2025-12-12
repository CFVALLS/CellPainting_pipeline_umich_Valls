#!/usr/bin/env python3
"""
run_cellprofiler_headless_v2.py

Enhanced version with progress monitoring and better output.

Usage:
    python run_cellprofiler_headless_v2.py --input /path/to/images --output /path/to/output
"""

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from collections import defaultdict


def validate_input_directory(input_dirs: list, verbose: bool = True) -> dict:
    """Validate input directories contain expected image files."""
    if isinstance(input_dirs, (str, Path)):
        input_dirs = [input_dirs]
    
    input_paths = [Path(d) for d in input_dirs]
    pattern = re.compile(r'.*_([A-P]\d{2}).*?F(\d+).*?C(\d{2})', re.IGNORECASE)
    
    channels_found = defaultdict(int)
    wells_found = set()
    sites_found = set()
    total_files = 0
    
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
    
    expected_channels = {'01': 'DNA', '02': 'ER', '03': 'RNA', '04': 'AGP', '05': 'Mito', '99': 'Cellpose Masks'}
    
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
        for ch in sorted(expected_channels.keys()):
            ch_name = expected_channels[ch]
            count = channels_found.get(ch, 0)
            status = "✓" if count > 0 else "✗ MISSING"
            print(f"  C{ch} ({ch_name:15s}): {count:4d} files {status}")
        
        print(f"\nWells found: {len(wells_found)} ({', '.join(sorted(wells_found)[:5])}" + 
              (f", ... (+{len(wells_found)-5} more)" if len(wells_found) > 5 else "") + ")")
        print(f"Sites found: {len(sites_found)} ({', '.join(sorted(sites_found)[:5])}" + 
              (f", ... (+{len(sites_found)-5} more)" if len(sites_found) > 5 else "") + ")")
        
        if results['missing_channels']:
            print(f"\n⚠ WARNING: Missing required channels: {', '.join(['C' + ch for ch in results['missing_channels']])}")
        
        if results['valid']:
            print("\n✓ VALIDATION PASSED")
        else:
            print("\n✗ VALIDATION FAILED: Missing required files")
        print("=" * 60 + "\n")
    
    return results


def monitor_progress(process, output_dir, total_image_sets):
    """Monitor CellProfiler progress and show progress bar."""
    import sys
    
    current_image = 0
    start_time = time.time()
    
    # Progress bar characters
    bar_length = 50
    
    print("\n" + "=" * 70)
    print("PIPELINE PROGRESS")
    print("=" * 70)
    
    while process.poll() is None:
        # Try to detect current image from output files or process output
        # This is a simple implementation - could be enhanced
        time.sleep(2)
        
        # Check if any output files exist
        output_path = Path(output_dir)
        if output_path.exists():
            csv_files = list(output_path.glob('*.csv'))
            txt_files = list(output_path.glob('*.txt'))
            if csv_files or txt_files:
                # Pipeline is producing output
                elapsed = time.time() - start_time
                print(f"\r⏱  Processing... Elapsed: {elapsed:.0f}s", end='', flush=True)
        
        time.sleep(1)
    
    elapsed = time.time() - start_time
    print(f"\r✓ Processing complete! Total time: {elapsed:.1f}s" + " " * 20)
    print("=" * 70 + "\n")


def run_cellprofiler(
    pipeline_file: str,
    input_dirs: list,
    output_dir: str,
    log_level: str = "INFO",
    num_workers: int = 1,
    show_progress: bool = True,
    additional_args: list = None
) -> int:
    """Run CellProfiler in headless mode with progress monitoring."""
    
    # Validate inputs
    if not os.path.isfile(pipeline_file):
        print(f"[ERROR] Pipeline file not found: {pipeline_file}", file=sys.stderr)
        return 1
    
    for input_dir in input_dirs:
        if not os.path.isdir(input_dir):
            print(f"[ERROR] Input directory not found: {input_dir}", file=sys.stderr)
            return 1
    
    os.makedirs(output_dir, exist_ok=True)
    
    # Build command
    cmd = ["cellprofiler", "-c", "-r", "-p", pipeline_file]
    
    for input_dir in input_dirs:
        cmd.extend(["-i", input_dir])
    
    cmd.extend(["-o", output_dir, f"--log-level={log_level}"])
    
    # Add parallel processing if workers > 1
    if num_workers > 1:
        cmd.extend(["-n", str(num_workers)])
    
    if additional_args:
        cmd.extend(additional_args)
    
    # Print configuration
    print("=" * 70)
    print("CELLPROFILER HEADLESS EXECUTION")
    print("=" * 70)
    print(f"Pipeline:  {pipeline_file}")
    print(f"Input directories ({len(input_dirs)}):")
    for i, input_dir in enumerate(input_dirs, 1):
        print(f"  {i}. {input_dir}")
    print(f"Output:    {output_dir}")
    print(f"Log Level: {log_level}")
    print(f"Workers:   {num_workers}" + (" (parallel processing enabled)" if num_workers > 1 else ""))
    if num_workers > 1:
        print(f"           → Expected speedup: ~{min(num_workers * 0.7, num_workers)}x")
    print("=" * 70)
    print(f"\nCommand: {' '.join(cmd)}\n")
    
    # Run CellProfiler
    try:
        start_time = time.time()
        
        # Start process
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1
        )
        
        # Monitor output with progress indication
        print("=" * 70)
        print("PIPELINE OUTPUT")
        print("=" * 70)
        
        current_image = 0
        total_images = None
        
        for line in iter(process.stdout.readline, ''):
            if not line:
                break
            
            # Parse progress from output
            img_match = re.search(r'Image # (\d+)', line)
            if img_match:
                current_image = int(img_match.group(1))
                
            module_match = re.search(r'module ([A-Za-z]+) #', line)
            if module_match:
                module_name = module_match.group(1)
                
            # Print key lines
            if 'Image #' in line or 'ERROR' in line or 'Warning' in line:
                # Create progress indicator
                if current_image > 0:
                    bar = f"[Image {current_image}]"
                    print(f"\r{bar} {line.strip()[:60]}", flush=True)
            
            # Check for errors
            if 'ERROR' in line.upper() or 'Error' in line:
                print(f"\n⚠ {line.strip()}", file=sys.stderr)
        
        process.wait()
        elapsed = time.time() - start_time
        
        print("\n" + "=" * 70)
        
        if process.returncode == 0:
            print(f"✓ SUCCESS! Pipeline completed in {elapsed:.1f}s")
            print(f"Results saved to: {output_dir}")
            
            # Show output files
            output_path = Path(output_dir)
            csv_files = list(output_path.glob('*.csv'))
            txt_files = list(output_path.glob('*.txt'))
            
            if csv_files or txt_files:
                print(f"\nOutput files ({len(csv_files) + len(txt_files)} total):")
                for f in sorted(csv_files + txt_files)[:10]:
                    size_mb = f.stat().st_size / (1024 * 1024)
                    print(f"  - {f.name} ({size_mb:.2f} MB)")
                if len(csv_files + txt_files) > 10:
                    print(f"  ... and {len(csv_files + txt_files) - 10} more files")
        else:
            print(f"✗ ERROR: Pipeline failed with exit code {process.returncode}")
        
        print("=" * 70)
        
        return process.returncode
        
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
    
    default_pipeline = script_dir / "cellpainting_valls_v3.cppipe"
    default_output = project_root / "results" / "cellprofiler_output"
    
    parser = argparse.ArgumentParser(
        description="Run CellProfiler pipeline in headless mode with progress monitoring",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "-i", "--input",
        required=True,
        action="append",
        help="Input directory(ies) to search recursively (can use multiple -i flags)"
    )
    
    parser.add_argument(
        "-o", "--output",
        default=str(default_output),
        help=f"Output directory for results"
    )
    
    parser.add_argument(
        "-p", "--pipeline",
        default=str(default_pipeline),
        help=f"Pipeline file (.cppipe)"
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="CellProfiler logging level"
    )
    
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Skip input directory validation check"
    )
    
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable progress monitoring"
    )
    
    parser.add_argument(
        "-n", "--workers",
        type=int,
        default=1,
        help="Number of parallel workers (default: 1). Recommended: 4-8 for multi-core systems. Max: number of image sets."
    )
    
    args = parser.parse_args()
    
    # Validate input directory first
    if not args.skip_validation:
        validation = validate_input_directory(args.input, verbose=True)
        if not validation['valid']:
            print("\n[ERROR] Input directory validation failed!", file=sys.stderr)
            sys.exit(1)
    
    # Run CellProfiler
    exit_code = run_cellprofiler(
        pipeline_file=args.pipeline,
        input_dirs=args.input,
        output_dir=args.output,
        log_level=args.log_level,
        num_workers=args.workers,
        show_progress=not args.no_progress,
        additional_args=None
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

