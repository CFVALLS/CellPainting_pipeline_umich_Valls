#!/usr/bin/env python3
"""
Fast script to merge .txt files from worker directories.

Merges files with the same name across all worker_XX directories.
"""

import sys
import pandas as pd
from pathlib import Path
from collections import defaultdict


def merge_worker_txts(input_dir: str, output_dir: str = None):
    """
    Merge .txt files from worker directories.
    
    Args:
        input_dir: Directory containing worker_XX subdirectories
        output_dir: Output directory (default: input_dir/merged)
    """
    input_path = Path(input_dir)
    
    if output_dir is None:
        output_path = input_path / "merged"
    else:
        output_path = Path(output_dir)
    
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Find all worker directories
    worker_dirs = sorted(input_path.glob("worker_*"))
    
    if not worker_dirs:
        print(f"[ERROR] No worker directories found in {input_dir}")
        return 1
    
    print(f"Found {len(worker_dirs)} worker directories")
    
    # Group .txt files by name across all workers
    files_by_name = defaultdict(list)
    
    for worker_dir in worker_dirs:
        for txt_file in worker_dir.glob("*.txt"):
            files_by_name[txt_file.name].append(txt_file)
    
    if not files_by_name:
        print(f"[ERROR] No .txt files found in worker directories")
        return 1
    
    print(f"Found {len(files_by_name)} unique file types to merge\n")
    
    # Merge each group
    for file_name, file_list in sorted(files_by_name.items()):
        output_file = output_path / file_name
        
        print(f"Merging {file_name} ({len(file_list)} workers)...", end=" ", flush=True)
        
        try:
            dfs = []
            for f in sorted(file_list):
                # Read tab-separated (CellProfiler default)
                df = pd.read_csv(f, sep='\t', low_memory=False)
                dfs.append(df)
            
            # Concatenate
            merged_df = pd.concat(dfs, ignore_index=True)
            
            # Sort by ImageNumber if present
            if 'ImageNumber' in merged_df.columns:
                if 'ObjectNumber' in merged_df.columns:
                    merged_df = merged_df.sort_values(['ImageNumber', 'ObjectNumber'])
                else:
                    merged_df = merged_df.sort_values('ImageNumber')
            
            # Write tab-separated
            merged_df.to_csv(output_file, sep='\t', index=False)
            
            size_mb = output_file.stat().st_size / (1024 * 1024)
            print(f"✓ {len(merged_df):,} rows ({size_mb:.1f} MB)")
        
        except Exception as e:
            print(f"✗ ERROR: {e}")
            return 1
    
    print(f"\n✓ All files merged to: {output_path}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python merge_worker_txts.py <input_dir> [output_dir]")
        print("\nExample:")
        print("  python merge_worker_txts.py /path/to/round1_cellprofiler_parallel")
        print("  python merge_worker_txts.py /path/to/parallel /path/to/merged")
        sys.exit(1)
    
    input_dir = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else None
    
    sys.exit(merge_worker_txts(input_dir, output_dir))

