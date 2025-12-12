#!/usr/bin/env python3
"""
merge_cellprofiler_outputs.py

Merge CellProfiler CSV outputs from parallel workers and prepare for Pycytominer.

Usage:
    python merge_cellprofiler_outputs.py -i /path/to/parallel_output -o /path/to/merged_output
"""

import argparse
import glob
import os
import pandas as pd
from pathlib import Path
from collections import defaultdict


def merge_worker_outputs(input_dir: str, output_dir: str, format: str = "csv", verbose: bool = True) -> dict:
    """
    Merge CSV outputs from all worker directories.
    
    Args:
        input_dir: Directory containing worker_XX subdirectories
        output_dir: Output directory for merged files
        format: Output format - "csv" or "txt" (tab-separated)
        verbose: Print progress
    
    Returns:
        Dictionary with merge statistics
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Find all worker directories
    worker_dirs = sorted(input_path.glob("worker_*"))
    
    if not worker_dirs:
        print(f"[ERROR] No worker directories found in {input_dir}")
        return {}
    
    if verbose:
        print("=" * 70)
        print("MERGING CELLPROFILER OUTPUTS")
        print("=" * 70)
        print(f"Input:  {input_dir}")
        print(f"Output: {output_dir}")
        print(f"Format: {format.upper()}")
        print(f"Workers: {len(worker_dirs)}")
        print("=" * 70 + "\n")
    
    # Find all output files across workers (CSV or TXT)
    output_files = defaultdict(list)
    
    for worker_dir in worker_dirs:
        # Look for both .csv and .txt files
        for ext in ["*.csv", "*.txt"]:
            for file_path in worker_dir.glob(ext):
                output_files[file_path.name].append(file_path)
    
    if not output_files:
        print(f"[ERROR] No CSV or TXT files found in worker directories")
        return {}
    
    merged_files = {}
    sep = "\t" if format == "txt" else ","
    extension = ".txt" if format == "txt" else ".csv"
    
    for file_name, file_list in sorted(output_files.items()):
        # Remove extension and add new one
        base_name = file_name.replace(".csv", "").replace(".txt", "")
        output_name = base_name + extension
        output_path_file = output_path / output_name
        
        if verbose:
            print(f"Merging {file_name} from {len(file_list)} workers...")
        
        try:
            dfs = []
            total_rows = 0
            
            for f in sorted(file_list):
                # Auto-detect separator (tab for .txt, comma for .csv)
                sep_char = "\t" if f.suffix == ".txt" else ","
                df = pd.read_csv(f, sep=sep_char)
                dfs.append(df)
                total_rows += len(df)
            
            if dfs:
                merged_df = pd.concat(dfs, ignore_index=True)
                
                # Sort by ImageNumber if present (for consistency)
                if 'ImageNumber' in merged_df.columns:
                    if 'ObjectNumber' in merged_df.columns:
                        merged_df = merged_df.sort_values(['ImageNumber', 'ObjectNumber'])
                    else:
                        merged_df = merged_df.sort_values('ImageNumber')
                
                # Save
                merged_df.to_csv(output_path_file, sep=sep, index=False)
                
                file_size_mb = output_path_file.stat().st_size / (1024 * 1024)
                
                merged_files[output_name] = {
                    'path': str(output_path_file),
                    'rows': len(merged_df),
                    'columns': len(merged_df.columns),
                    'size_mb': file_size_mb,
                    'workers': len(file_list)
                }
                
                if verbose:
                    print(f"  ✓ {output_name}: {len(merged_df):,} rows × {len(merged_df.columns)} cols ({file_size_mb:.2f} MB)")
        
        except Exception as e:
            print(f"  ✗ Error merging {file_name}: {e}")
    
    if verbose:
        print("\n" + "=" * 70)
        print("MERGE SUMMARY")
        print("=" * 70)
        print(f"Files merged: {len(merged_files)}")
        total_rows = sum(f['rows'] for f in merged_files.values())
        total_size = sum(f['size_mb'] for f in merged_files.values())
        print(f"Total rows: {total_rows:,}")
        print(f"Total size: {total_size:.2f} MB")
        print(f"Output directory: {output_dir}")
        print("=" * 70)
    
    return merged_files


def main():
    parser = argparse.ArgumentParser(
        description="Merge CellProfiler CSV outputs from parallel workers",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Merge to CSV format (default)
    python merge_cellprofiler_outputs.py -i /path/to/parallel_output -o /path/to/merged
    
    # Merge to TXT format (tab-separated, for Pycytominer)
    python merge_cellprofiler_outputs.py -i /path/to/parallel_output -o /path/to/merged --format txt
"""
    )
    
    parser.add_argument(
        "-i", "--input",
        required=True,
        help="Input directory containing worker_XX subdirectories"
    )
    
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output directory for merged files"
    )
    
    parser.add_argument(
        "--format",
        choices=["csv", "txt"],
        default="csv",
        help="Output format: csv (comma-separated) or txt (tab-separated, for Pycytominer)"
    )
    
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress output"
    )
    
    args = parser.parse_args()
    
    merge_worker_outputs(
        input_dir=args.input,
        output_dir=args.output,
        format=args.format,
        verbose=not args.quiet
    )


if __name__ == "__main__":
    main()

