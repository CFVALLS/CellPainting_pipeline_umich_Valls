#!/usr/bin/env python3
"""
run_cellprofiler_parallel_v2.py

Parallel CellProfiler execution using --first-image-set / --last-image-set.
Splits image sets across N workers, runs in parallel, then merges CSV outputs.

Usage:
    python run_cellprofiler_parallel_v2.py -i /path/to/images -o /path/to/output -n 8
"""

import argparse
import os
import re
import subprocess
import sys
import time
import glob
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict


def count_image_sets(input_dir: str, verbose: bool = True) -> int:
    """
    Count unique image sets based on Well+Site metadata.
    Each image set = one Well+Site combination with all channels.
    """
    input_path = Path(input_dir)
    pattern = re.compile(r'.*_(?P<Well>[A-P][0-9]{2}).*?F(?P<Site>[0-9]+).*?C(?P<Channel>[0-9]+)')
    
    image_sets = set()
    
    for ext in ['.tif', '.tiff', '.png']:
        for img_file in input_path.rglob(f'*{ext}'):
            match = pattern.match(img_file.name)
            if match:
                well = match.group('Well')
                site = match.group('Site')
                image_sets.add((well, site))
    
    if verbose:
        print(f"Found {len(image_sets)} unique image sets (Well+Site combinations)")
    
    return len(image_sets)


def run_worker(
    worker_id: int,
    pipeline_file: str,
    input_dir: str,
    output_dir: str,
    first_image: int,
    last_image: int,
    log_level: str = "WARNING",
    timeout_hours: int = None
) -> dict:
    """Run a single CellProfiler worker on a subset of image sets."""
    
    worker_output = Path(output_dir) / f"worker_{worker_id:02d}"
    worker_output.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        "cellprofiler", "-c", "-r",
        "-p", pipeline_file,
        "-i", input_dir,
        "-o", str(worker_output),
        f"--log-level={log_level}",
        f"--first-image-set={first_image}",
        f"--last-image-set={last_image}"
    ]
    
    start_time = time.time()
    
    try:
        timeout_seconds = 3600 * timeout_hours if timeout_hours else None
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds  # None = no timeout
        )
        
        elapsed = time.time() - start_time
        
        return {
            'worker_id': worker_id,
            'first_image': first_image,
            'last_image': last_image,
            'n_images': last_image - first_image + 1,
            'returncode': result.returncode,
            'elapsed': elapsed,
            'output_dir': str(worker_output),
            'stdout': result.stdout[-2000:] if result.stdout else "",  # Last 2000 chars
            'stderr': result.stderr[-2000:] if result.stderr else ""
        }
        
    except subprocess.TimeoutExpired:
        # Check if any output was produced before timeout
        csv_files = list(worker_output.glob("*.csv"))
        partial_output = f"TIMEOUT after {timeout_hours}h" if timeout_hours else "TIMEOUT"
        if csv_files:
            partial_output += f" (partial output: {len(csv_files)} CSVs)"
        
        return {
            'worker_id': worker_id,
            'first_image': first_image,
            'last_image': last_image,
            'n_images': last_image - first_image + 1,
            'returncode': -1,
            'elapsed': time.time() - start_time,
            'output_dir': str(worker_output),
            'stdout': "",
            'stderr': partial_output
        }
    except Exception as e:
        return {
            'worker_id': worker_id,
            'first_image': first_image,
            'last_image': last_image,
            'n_images': last_image - first_image + 1,
            'returncode': -1,
            'elapsed': time.time() - start_time,
            'output_dir': str(worker_output),
            'stdout': "",
            'stderr': str(e)
        }


def merge_csv_outputs(output_dir: str, n_workers: int, verbose: bool = True) -> dict:
    """Merge CSV outputs from all workers into single files."""
    
    output_path = Path(output_dir)
    merged_dir = output_path / "merged"
    merged_dir.mkdir(parents=True, exist_ok=True)
    
    # Find all CSV files from worker directories
    csv_files = defaultdict(list)
    
    for worker_id in range(n_workers):
        worker_dir = output_path / f"worker_{worker_id:02d}"
        if worker_dir.exists():
            for csv_file in worker_dir.glob("*.csv"):
                csv_files[csv_file.name].append(csv_file)
    
    merged_files = {}
    
    for csv_name, file_list in csv_files.items():
        if verbose:
            print(f"  Merging {csv_name} from {len(file_list)} workers...")
        
        try:
            # Read and concatenate all CSVs
            dfs = []
            for f in sorted(file_list):
                df = pd.read_csv(f)
                dfs.append(df)
            
            if dfs:
                merged_df = pd.concat(dfs, ignore_index=True)
                
                # Sort by ImageNumber if present
                if 'ImageNumber' in merged_df.columns:
                    merged_df = merged_df.sort_values('ImageNumber')
                
                merged_path = merged_dir / csv_name
                merged_df.to_csv(merged_path, index=False)
                merged_files[csv_name] = {
                    'path': str(merged_path),
                    'rows': len(merged_df),
                    'size_mb': merged_path.stat().st_size / (1024 * 1024)
                }
        except Exception as e:
            print(f"  ⚠ Error merging {csv_name}: {e}")
    
    return merged_files


def validate_input_directory(input_dir: str, verbose: bool = True) -> dict:
    """Validate input directory contains expected image files."""
    
    input_path = Path(input_dir)
    pattern = re.compile(r'.*_(?P<Well>[A-P][0-9]{2}).*?F(?P<Site>[0-9]+).*?C(?P<Channel>[0-9]+)')
    
    channels_found = defaultdict(int)
    wells_found = set()
    sites_found = set()
    total_files = 0
    
    for ext in ['.tif', '.tiff', '.png']:
        for img_file in input_path.rglob(f'*{ext}'):
            match = pattern.match(img_file.name)
            if match:
                total_files += 1
                channel = match.group('Channel')
                well = match.group('Well')
                site = match.group('Site')
                channels_found[channel] += 1
                wells_found.add(well)
                sites_found.add(site)
    
    expected_channels = {'01': 'DNA', '02': 'ER', '03': 'RNA', '04': 'AGP', '05': 'Mito', '99': 'Cellpose'}
    
    results = {
        'total_files': total_files,
        'channels_found': dict(channels_found),
        'wells_found': sorted(wells_found),
        'sites_found': sorted(sites_found),
        'n_image_sets': len(wells_found) * len(sites_found) if wells_found and sites_found else 0,
        'valid': total_files > 0 and all(ch in channels_found for ch in expected_channels)
    }
    
    if verbose:
        print("\n" + "=" * 70)
        print("INPUT VALIDATION")
        print("=" * 70)
        print(f"Directory: {input_dir}")
        print(f"Total files: {total_files}")
        print(f"\nChannels:")
        for ch in sorted(expected_channels.keys()):
            ch_name = expected_channels[ch]
            count = channels_found.get(ch, 0)
            status = "✓" if count > 0 else "✗"
            print(f"  C{ch} ({ch_name:10s}): {count:4d} {status}")
        print(f"\nWells: {len(wells_found)} | Sites: {len(sites_found)}")
        print(f"Image sets: {results['n_image_sets']}")
        print("=" * 70)
    
    return results


def run_parallel(
    pipeline_file: str,
    input_dir: str,
    output_dir: str,
    n_workers: int = 4,
    log_level: str = "WARNING",
    skip_merge: bool = False,
    timeout_hours: int = None
) -> int:
    """Run CellProfiler in parallel across multiple workers."""
    
    # Validate inputs
    if not os.path.isfile(pipeline_file):
        print(f"[ERROR] Pipeline not found: {pipeline_file}")
        return 1
    
    if not os.path.isdir(input_dir):
        print(f"[ERROR] Input directory not found: {input_dir}")
        return 1
    
    # Validate and count image sets
    validation = validate_input_directory(input_dir)
    if not validation['valid']:
        print("[ERROR] Input validation failed!")
        return 1
    
    n_image_sets = validation['n_image_sets']
    
    if n_image_sets == 0:
        print("[ERROR] No image sets found!")
        return 1
    
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    # Calculate image ranges for each worker
    images_per_worker = n_image_sets // n_workers
    remainder = n_image_sets % n_workers
    
    worker_ranges = []
    current = 1
    
    for i in range(n_workers):
        # Distribute remainder across first workers
        n_images = images_per_worker + (1 if i < remainder else 0)
        if n_images > 0:
            worker_ranges.append((current, current + n_images - 1))
            current += n_images
    
    # Adjust n_workers if we have fewer ranges
    actual_workers = len(worker_ranges)
    
    print("\n" + "=" * 70)
    print("PARALLEL CELLPROFILER EXECUTION")
    print("=" * 70)
    print(f"Pipeline:     {pipeline_file}")
    print(f"Input:        {input_dir}")
    print(f"Output:       {output_dir}")
    print(f"Image sets:   {n_image_sets}")
    print(f"Workers:      {actual_workers}")
    if timeout_hours:
        print(f"Timeout:      {timeout_hours}h per worker")
    else:
        print(f"Timeout:      None (run until completion)")
    print(f"\nWork distribution:")
    for i, (first, last) in enumerate(worker_ranges):
        print(f"  Worker {i}: images {first}-{last} ({last - first + 1} sets)")
    print("=" * 70 + "\n")
    
    # Run workers in parallel
    start_time = time.time()
    results = []
    
    print("Starting workers...")
    
    with ProcessPoolExecutor(max_workers=actual_workers) as executor:
        futures = {}
        
        for i, (first, last) in enumerate(worker_ranges):
            future = executor.submit(
                run_worker,
                worker_id=i,
                pipeline_file=pipeline_file,
                input_dir=input_dir,
                output_dir=output_dir,
                first_image=first,
                last_image=last,
                log_level=log_level,
                timeout_hours=timeout_hours
            )
            futures[future] = i
        
        # Monitor completion
        for future in as_completed(futures):
            worker_id = futures[future]
            try:
                result = future.result()
                results.append(result)
                
                status = "✓" if result['returncode'] == 0 else "✗"
                print(f"  Worker {worker_id} {status} ({result['n_images']} images in {result['elapsed']:.1f}s)")
                
                if result['returncode'] != 0 and result['stderr']:
                    print(f"    Error: {result['stderr'][:200]}")
                    
            except Exception as e:
                print(f"  Worker {worker_id} ✗ Exception: {e}")
                results.append({
                    'worker_id': worker_id,
                    'returncode': -1,
                    'stderr': str(e)
                })
    
    total_time = time.time() - start_time
    
    # Summary
    print("\n" + "=" * 70)
    print("EXECUTION SUMMARY")
    print("=" * 70)
    
    successful = sum(1 for r in results if r['returncode'] == 0)
    failed = len(results) - successful
    
    print(f"Workers completed: {successful}/{len(results)}")
    print(f"Total time: {total_time:.1f}s ({total_time/60:.1f} min)")
    
    if successful > 0:
        avg_time = sum(r['elapsed'] for r in results if r['returncode'] == 0) / successful
        print(f"Avg time per worker: {avg_time:.1f}s")
        print(f"Throughput: {n_image_sets / total_time:.1f} images/sec")
        
        # Compare to single-threaded estimate
        estimated_single = avg_time * n_workers
        speedup = estimated_single / total_time
        print(f"Estimated speedup: {speedup:.1f}x")
    
    # Merge outputs
    if not skip_merge and successful > 0:
        print("\n" + "-" * 70)
        print("MERGING OUTPUTS")
        print("-" * 70)
        
        merged = merge_csv_outputs(output_dir, actual_workers)
        
        print(f"\nMerged {len(merged)} CSV files:")
        for name, info in sorted(merged.items()):
            print(f"  {name}: {info['rows']} rows ({info['size_mb']:.2f} MB)")
        
        print(f"\nMerged results in: {output_dir}/merged/")
    
    print("=" * 70)
    
    return 0 if failed == 0 else 1


def main():
    script_dir = Path(__file__).parent.absolute()
    default_pipeline = script_dir / "cellpainting_valls_v3.cppipe"
    
    parser = argparse.ArgumentParser(
        description="Run CellProfiler in parallel across multiple workers",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Run with 8 workers
    python run_cellprofiler_parallel_v2.py -i /path/to/images -o /path/to/output -n 8
    
    # Use specific pipeline
    python run_cellprofiler_parallel_v2.py -i /path/to/images -o /path/to/output -p my_pipeline.cppipe -n 4
"""
    )
    
    parser.add_argument(
        "-i", "--input",
        required=True,
        help="Input directory containing images"
    )
    
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output directory for results"
    )
    
    parser.add_argument(
        "-p", "--pipeline",
        default=str(default_pipeline),
        help="CellProfiler pipeline file (.cppipe)"
    )
    
    parser.add_argument(
        "-n", "--workers",
        type=int,
        default=4,
        help="Number of parallel workers (default: 4)"
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="WARNING",
        help="CellProfiler log level (default: WARNING for less output)"
    )
    
    parser.add_argument(
        "--skip-merge",
        action="store_true",
        help="Skip merging CSV outputs (keep separate worker outputs)"
    )
    
    parser.add_argument(
        "--timeout-hours",
        type=int,
        default=None,
        help="Timeout per worker in hours (default: no timeout, run until completion)"
    )
    
    args = parser.parse_args()
    
    exit_code = run_parallel(
        pipeline_file=args.pipeline,
        input_dir=args.input,
        output_dir=args.output,
        n_workers=args.workers,
        log_level=args.log_level,
        skip_merge=args.skip_merge,
        timeout_hours=args.timeout_hours
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

