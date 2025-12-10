#!/usr/bin/env python3
"""
validate_inputs.py

Comprehensive validation and analysis of input data for CellProfiler pipeline.

Checks:
  - File naming patterns
  - Required channels presence
  - Image dimensions and file sizes
  - Complete image sets
  - Missing combinations
  - Data distribution across wells and sites

Usage:
    python validate_inputs.py /path/to/data/root
    python validate_inputs.py /path/to/data/root --detailed
"""

import argparse
import re
import sys
from pathlib import Path
from collections import defaultdict, Counter
import warnings

# Optional: try to import image libraries for dimension checking
try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False


class ImageSetValidator:
    """Validator for CellProfiler pipeline inputs."""
    
    # Expected channels
    EXPECTED_CHANNELS = {
        '01': 'DNA (DAPI)',
        '02': 'ER',
        '03': 'RNA',
        '04': 'AGP (Golgi)',
        '05': 'Mito',
        '99': 'Cellpose Masks'
    }
    
    # File naming pattern: *_<Well>_*F<Site>*C<Channel>
    FILE_PATTERN = re.compile(r'.*_([A-P]\d{2}).*?F(\d+).*?C(\d{2})', re.IGNORECASE)
    
    def __init__(self, input_dirs: list):
        """
        Initialize validator.
        
        Args:
            input_dirs: List of directories to search (e.g., [corrected_dir, segmented_dir])
        """
        if isinstance(input_dirs, (str, Path)):
            input_dirs = [input_dirs]
        self.input_dirs = [Path(d) for d in input_dirs]
        self.files_by_channel = defaultdict(list)
        self.image_sets = defaultdict(lambda: defaultdict(list))  # {(well, site): {channel: [files]}}
        self.file_info = {}  # {file_path: {size, dimensions, etc}}
        self.wells_found = set()
        self.sites_found = set()
        self.files_by_directory = defaultdict(int)  # Count files per directory
        
    def scan_directory(self):
        """Scan directories for image files."""
        print(f"Scanning {len(self.input_dirs)} director{'y' if len(self.input_dirs) == 1 else 'ies'}:")
        for d in self.input_dirs:
            print(f"  - {d}")
        print("This may take a moment for large datasets...\n")
        
        image_extensions = ['.tif', '.tiff', '.png', '.jpg', '.jpeg']
        total_scanned = 0
        
        for input_dir in self.input_dirs:
            dir_file_count = 0
            for ext in image_extensions:
                for img_file in input_dir.rglob(f'*{ext}'):
                    total_scanned += 1
                    match = self.FILE_PATTERN.match(img_file.name)
                    
                    if match:
                        well, site, channel = match.groups()
                        well = well.upper()
                        
                        # Store file info
                        self.files_by_channel[channel].append(img_file)
                        self.image_sets[(well, site)][channel].append(img_file)
                        self.wells_found.add(well)
                        self.sites_found.add(site)
                        dir_file_count += 1
                        
                        # Get file info
                        self.file_info[img_file] = self._get_file_info(img_file)
            
            self.files_by_directory[str(input_dir)] = dir_file_count
        
        print(f"Scanned {total_scanned} image files")
        print(f"Found {len(self.file_info)} files matching pattern")
        print("\nFiles per directory:")
        for dir_path, count in self.files_by_directory.items():
            print(f"  {Path(dir_path).name}: {count} files")
        print()
        
    def _get_file_info(self, file_path: Path) -> dict:
        """Extract file information."""
        info = {
            'size_mb': file_path.stat().st_size / (1024 * 1024),
            'dimensions': None,
            'dtype': None
        }
        
        # Try to get image dimensions
        if HAS_PIL:
            try:
                with Image.open(file_path) as img:
                    info['dimensions'] = img.size  # (width, height)
                    info['mode'] = img.mode
            except Exception:
                pass
        
        return info
    
    def validate_channels(self) -> dict:
        """Validate that all required channels are present."""
        results = {
            'all_present': True,
            'missing': [],
            'extra': []
        }
        
        found_channels = set(self.files_by_channel.keys())
        expected_channels = set(self.EXPECTED_CHANNELS.keys())
        
        results['missing'] = sorted(expected_channels - found_channels)
        results['extra'] = sorted(found_channels - expected_channels)
        results['all_present'] = len(results['missing']) == 0
        
        return results
    
    def analyze_image_sets(self) -> dict:
        """Analyze completeness of image sets."""
        complete_sets = []
        incomplete_sets = []
        
        for (well, site), channels in self.image_sets.items():
            channels_present = set(channels.keys())
            expected = set(self.EXPECTED_CHANNELS.keys())
            
            if channels_present == expected:
                complete_sets.append((well, site))
            else:
                missing = expected - channels_present
                incomplete_sets.append({
                    'well': well,
                    'site': site,
                    'missing_channels': sorted(missing),
                    'present_channels': sorted(channels_present)
                })
        
        return {
            'complete': complete_sets,
            'incomplete': incomplete_sets,
            'total_sets': len(self.image_sets),
            'complete_count': len(complete_sets),
            'incomplete_count': len(incomplete_sets)
        }
    
    def analyze_file_sizes(self) -> dict:
        """Analyze file size statistics."""
        sizes_by_channel = defaultdict(list)
        
        for img_file, info in self.file_info.items():
            match = self.FILE_PATTERN.match(img_file.name)
            if match:
                _, _, channel = match.groups()
                sizes_by_channel[channel].append(info['size_mb'])
        
        stats = {}
        for channel, sizes in sizes_by_channel.items():
            if sizes:
                stats[channel] = {
                    'count': len(sizes),
                    'total_mb': sum(sizes),
                    'mean_mb': sum(sizes) / len(sizes),
                    'min_mb': min(sizes),
                    'max_mb': max(sizes)
                }
        
        return stats
    
    def analyze_dimensions(self) -> dict:
        """Analyze image dimensions."""
        if not HAS_PIL:
            return {'available': False}
        
        dims_by_channel = defaultdict(list)
        
        for img_file, info in self.file_info.items():
            if info['dimensions']:
                match = self.FILE_PATTERN.match(img_file.name)
                if match:
                    _, _, channel = match.groups()
                    dims_by_channel[channel].append(info['dimensions'])
        
        stats = {}
        for channel, dims in dims_by_channel.items():
            if dims:
                unique_dims = set(dims)
                stats[channel] = {
                    'unique_dimensions': sorted(unique_dims),
                    'consistent': len(unique_dims) == 1,
                    'most_common': Counter(dims).most_common(1)[0] if dims else None
                }
        
        return {'available': True, 'stats': stats}
    
    def get_well_site_distribution(self) -> dict:
        """Get distribution of sites per well."""
        sites_per_well = defaultdict(set)
        
        for (well, site), _ in self.image_sets.items():
            sites_per_well[well].add(site)
        
        return {well: sorted(sites) for well, sites in sorted(sites_per_well.items())}
    
    def print_report(self, detailed: bool = False):
        """Print comprehensive validation report."""
        print("=" * 80)
        print("CELLPROFILER PIPELINE INPUT VALIDATION REPORT")
        print("=" * 80)
        print(f"Input directories ({len(self.input_dirs)}):")
        for d in self.input_dirs:
            print(f"  - {d}")
        print()
        
        # 1. CHANNEL VALIDATION
        print("─" * 80)
        print("1. CHANNEL VALIDATION")
        print("─" * 80)
        
        channel_validation = self.validate_channels()
        
        for ch_num in sorted(self.EXPECTED_CHANNELS.keys()):
            ch_name = self.EXPECTED_CHANNELS[ch_num]
            count = len(self.files_by_channel.get(ch_num, []))
            
            if ch_num in self.files_by_channel:
                print(f"  [✓] Channel {ch_num} ({ch_name:20s}): {count:5d} files")
            else:
                print(f"  [✗] Channel {ch_num} ({ch_name:20s}): {count:5d} files  *** MISSING ***")
        
        if channel_validation['extra']:
            print(f"\n  ⚠ Extra channels found: {', '.join(['C' + ch for ch in channel_validation['extra']])}")
        
        total_files = sum(len(files) for files in self.files_by_channel.values())
        print(f"\n  Total files: {total_files}")
        
        # 2. IMAGE SETS ANALYSIS
        print("\n" + "─" * 80)
        print("2. IMAGE SETS ANALYSIS")
        print("─" * 80)
        
        sets_analysis = self.analyze_image_sets()
        
        print(f"  Total image sets: {sets_analysis['total_sets']}")
        print(f"  Complete sets (all 6 channels): {sets_analysis['complete_count']} "
              f"({sets_analysis['complete_count']/max(sets_analysis['total_sets'],1)*100:.1f}%)")
        print(f"  Incomplete sets: {sets_analysis['incomplete_count']}")
        
        if sets_analysis['incomplete_count'] > 0 and detailed:
            print("\n  Incomplete sets detail:")
            for inc_set in sets_analysis['incomplete'][:10]:  # Show first 10
                print(f"    Well {inc_set['well']}, Site F{inc_set['site']}: "
                      f"Missing channels {', '.join(['C'+ch for ch in inc_set['missing_channels']])}")
            if sets_analysis['incomplete_count'] > 10:
                print(f"    ... and {sets_analysis['incomplete_count'] - 10} more")
        
        # 3. WELLS AND SITES
        print("\n" + "─" * 80)
        print("3. WELLS AND SITES DISTRIBUTION")
        print("─" * 80)
        
        wells_list = sorted(self.wells_found)
        sites_list = sorted(self.sites_found)
        
        print(f"  Total wells: {len(wells_list)}")
        if wells_list:
            for i in range(0, len(wells_list), 15):
                print(f"    {', '.join(wells_list[i:i+15])}")
        
        print(f"\n  Total sites: {len(sites_list)}")
        if sites_list:
            sites_formatted = [f"F{s}" for s in sites_list]
            for i in range(0, len(sites_formatted), 15):
                print(f"    {', '.join(sites_formatted[i:i+15])}")
        
        if detailed:
            print("\n  Sites per well:")
            dist = self.get_well_site_distribution()
            for well in sorted(dist.keys())[:10]:  # Show first 10 wells
                sites = [f"F{s}" for s in dist[well]]
                print(f"    {well}: {', '.join(sites)} ({len(sites)} sites)")
            if len(dist) > 10:
                print(f"    ... and {len(dist) - 10} more wells")
        
        # 4. FILE SIZE ANALYSIS
        print("\n" + "─" * 80)
        print("4. FILE SIZE ANALYSIS")
        print("─" * 80)
        
        size_stats = self.analyze_file_sizes()
        
        for ch_num in sorted(self.EXPECTED_CHANNELS.keys()):
            if ch_num in size_stats:
                stats = size_stats[ch_num]
                ch_name = self.EXPECTED_CHANNELS[ch_num]
                print(f"  Channel {ch_num} ({ch_name:20s}):")
                print(f"    Total: {stats['total_mb']:.1f} MB, "
                      f"Mean: {stats['mean_mb']:.2f} MB, "
                      f"Range: {stats['min_mb']:.2f}-{stats['max_mb']:.2f} MB")
        
        total_size = sum(info['size_mb'] for info in self.file_info.values())
        print(f"\n  Total dataset size: {total_size:.1f} MB ({total_size/1024:.2f} GB)")
        
        # 5. IMAGE DIMENSIONS
        print("\n" + "─" * 80)
        print("5. IMAGE DIMENSIONS")
        print("─" * 80)
        
        dim_analysis = self.analyze_dimensions()
        
        if not dim_analysis['available']:
            print("  [!] PIL not available - cannot check image dimensions")
            print("      Install with: pip install Pillow")
        else:
            dims_stats = dim_analysis['stats']
            if dims_stats:
                for ch_num in sorted(self.EXPECTED_CHANNELS.keys()):
                    if ch_num in dims_stats:
                        stats = dims_stats[ch_num]
                        ch_name = self.EXPECTED_CHANNELS[ch_num]
                        
                        if stats['consistent']:
                            dims = stats['unique_dimensions'][0]
                            print(f"  [✓] Channel {ch_num} ({ch_name:20s}): {dims[0]}x{dims[1]} pixels (consistent)")
                        else:
                            print(f"  [⚠] Channel {ch_num} ({ch_name:20s}): "
                                  f"Multiple dimensions found: {stats['unique_dimensions']}")
                            if stats['most_common']:
                                dims, count = stats['most_common']
                                print(f"      Most common: {dims[0]}x{dims[1]} ({count} images)")
            else:
                print("  [!] Could not read image dimensions")
        
        # 6. EXAMPLE FILES
        if detailed:
            print("\n" + "─" * 80)
            print("6. EXAMPLE FILES (first 2 per channel)")
            print("─" * 80)
            
            for ch_num in sorted(self.EXPECTED_CHANNELS.keys()):
                if ch_num in self.files_by_channel:
                    ch_name = self.EXPECTED_CHANNELS[ch_num]
                    print(f"  Channel {ch_num} ({ch_name}):")
                    for file_path in self.files_by_channel[ch_num][:2]:
                        # Find which input dir this file is in
                        for input_dir in self.input_dirs:
                            try:
                                rel_path = file_path.relative_to(input_dir)
                                print(f"    [{input_dir.name}] {rel_path}")
                                break
                            except ValueError:
                                continue
        
        # FINAL VERDICT
        print("\n" + "=" * 80)
        print("VALIDATION SUMMARY")
        print("=" * 80)
        
        issues = []
        warnings_list = []
        
        # Critical issues
        if total_files == 0:
            issues.append("No matching files found")
        
        if not channel_validation['all_present']:
            missing_str = ', '.join([f"C{ch}" for ch in channel_validation['missing']])
            issues.append(f"Missing required channels: {missing_str}")
        
        if sets_analysis['complete_count'] == 0:
            issues.append("No complete image sets found (need all 6 channels per well/site)")
        
        # Warnings
        if sets_analysis['incomplete_count'] > 0:
            pct_incomplete = sets_analysis['incomplete_count'] / sets_analysis['total_sets'] * 100
            warnings_list.append(f"{sets_analysis['incomplete_count']} incomplete sets ({pct_incomplete:.1f}%)")
        
        if dim_analysis['available'] and dim_analysis['stats']:
            inconsistent = [ch for ch, stats in dim_analysis['stats'].items() 
                          if not stats['consistent']]
            if inconsistent:
                warnings_list.append(f"Inconsistent dimensions in channels: {', '.join(['C'+ch for ch in inconsistent])}")
        
        # Print verdict
        if issues:
            print("  [✗] VALIDATION FAILED\n")
            for issue in issues:
                print(f"      ✗ {issue}")
            print("\n  Pipeline will likely FAIL. Fix these issues before proceeding.")
            return False
        elif warnings_list:
            print("  [⚠] VALIDATION PASSED WITH WARNINGS\n")
            for warning in warnings_list:
                print(f"      ⚠ {warning}")
            print(f"\n  Pipeline may run, but you have {sets_analysis['complete_count']} complete image sets.")
            print("  Review warnings above.")
            return True
        else:
            print("  [✓] VALIDATION PASSED\n")
            print(f"      ✓ All required channels present")
            print(f"      ✓ {sets_analysis['complete_count']} complete image sets")
            print(f"      ✓ Ready to process")
            print("\n  You can run the pipeline with:")
            if len(self.input_dirs) == 1:
                print(f"    python run_cellprofiler_headless.py -i {self.input_dirs[0]} -o /path/to/output")
            else:
                dirs_str = ' '.join([str(d) for d in self.input_dirs])
                print(f"    python run_cellprofiler_headless.py -i {dirs_str} -o /path/to/output")
            return True


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Comprehensive validation of CellProfiler pipeline inputs",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
This script performs comprehensive validation including:
  - File naming pattern validation
  - Required channels check (C01-C05, C99)
  - Image set completeness analysis
  - File size statistics
  - Image dimension consistency
  - Wells and sites distribution

Expected file naming: *_<Well>_*F<Site>*C<Channel>
  Example: corrected_A01_F001_C01.tif

Required channels:
  C01: DNA, C02: ER, C03: RNA, C04: AGP, C05: Mito
  C99: Cellpose masks

Examples:
  # Single directory (searches recursively)
  python validate_inputs.py /data/cellpainting/round1
  
  # Multiple directories (images and masks in separate folders)
  python validate_inputs.py /data/round1_corrected /data/round1_segmented
  
  # With detailed output
  python validate_inputs.py /data/round1_corrected /data/round1_segmented --detailed
        """
    )
    
    parser.add_argument(
        "input_dirs",
        nargs="+",
        help="Directory(ies) to validate (searched recursively). "
             "Can specify multiple directories if images and masks are separate "
             "(e.g., round1_corrected round1_segmented)"
    )
    
    parser.add_argument(
        "-d", "--detailed",
        action="store_true",
        help="Show detailed analysis including example files and incomplete sets"
    )
    
    args = parser.parse_args()
    
    # Check if directories exist
    input_paths = []
    for dir_path in args.input_dirs:
        input_path = Path(dir_path)
        if not input_path.exists():
            print(f"[ERROR] Directory does not exist: {dir_path}", file=sys.stderr)
            sys.exit(1)
        
        if not input_path.is_dir():
            print(f"[ERROR] Path is not a directory: {dir_path}", file=sys.stderr)
            sys.exit(1)
        
        input_paths.append(input_path)
    
    # Run validation
    validator = ImageSetValidator(input_paths)
    validator.scan_directory()
    is_valid = validator.print_report(detailed=args.detailed)
    
    print("=" * 80)
    print()
    
    # Exit with appropriate code
    sys.exit(0 if is_valid else 1)


if __name__ == "__main__":
    main()

