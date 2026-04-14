import os
from PIL import Image
import piexif
import re
import argparse
from pathlib import Path

def parse_google_maps_coords(coords_str):
    """
    Parse Google Maps coordinates format (e.g. "35°39'30.9"N 139°44'43.6"E")
    
    Args:
        coords_str (str): Coordinates string from Google Maps
        
    Returns:
        tuple: (latitude, longitude) in decimal degrees
    """
    # More flexible pattern that can handle various formats
    pattern = r"""
        (\d+(?:\.\d+)?)°\s*                # Degrees (with optional decimal)
        (?:(\d+(?:\.\d+)?)')??\s*          # Optional minutes (with optional decimal)
        (?:([\d.]+)")??\s*                 # Optional seconds (with optional decimal)
        ([NSEW])                           # Direction
    """
    
    matches = re.findall(pattern, coords_str, re.VERBOSE)
    if len(matches) != 2:
        raise ValueError(f"Invalid Google Maps coordinates format: {coords_str}")
    
    def convert_to_decimal(deg, min, sec, direction):
        # Handle empty strings for optional components
        deg = float(deg)
        min = float(min) if min else 0
        sec = float(sec) if sec else 0
        
        decimal = deg + min/60 + sec/3600
        if direction in ['S', 'W']:
            decimal = -decimal
        return decimal
    
    lat = convert_to_decimal(*matches[0])
    lon = convert_to_decimal(*matches[1])
    
    return (lat, lon)

def add_gps_to_photo(src_path, dest_path, gps_coords, preserve_original=True):
    """
    Add GPS coordinates to a photo's EXIF data without modifying the image itself.
    
    Args:
        src_path (str): Source path of the photo
        dest_path (str): Destination path to save the modified photo
        gps_coords (tuple or str): Either tuple of (latitude, longitude) in decimal degrees
                                 or Google Maps format string
        preserve_original (bool): Whether to preserve all original EXIF data
    """
    # Parse coordinates if they're in Google Maps format
    if isinstance(gps_coords, str):
        try:
            gps_coords = parse_google_maps_coords(gps_coords)
            print(f"Converted coordinates to: {gps_coords}")
        except ValueError as e:
            print(f"Error parsing coordinates: {str(e)}")
            return False
    
    try:
        # Create destination directory if it doesn't exist
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        
        # First, copy the original file to preserve all image data
        with open(src_path, 'rb') as src_file:
            with open(dest_path, 'wb') as dest_file:
                dest_file.write(src_file.read())
        
        # Now modify only the EXIF data in the copied file
        try:
            exif_dict = piexif.load(dest_path)
        except (KeyError, ValueError):
            exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}
        
        # Add GPS data
        lat, lon = gps_coords
        
        # Convert decimal coordinates to degrees, minutes, seconds
        lat_deg = abs(lat)
        lat_deg_int = int(lat_deg)
        lat_min = (lat_deg - lat_deg_int) * 60
        lat_min_int = int(lat_min)
        lat_sec = int((lat_min - lat_min_int) * 60 * 100)
        
        lon_deg = abs(lon)
        lon_deg_int = int(lon_deg)
        lon_min = (lon_deg - lon_deg_int) * 60
        lon_min_int = int(lon_min)
        lon_sec = int((lon_min - lon_min_int) * 60 * 100)
        
        # Set latitude ref
        lat_ref = 'N' if lat >= 0 else 'S'
        lon_ref = 'E' if lon >= 0 else 'W'
        
        # Create GPS dictionary if it doesn't exist
        if not preserve_original or "GPS" not in exif_dict:
            exif_dict["GPS"] = {}
        
        # Set GPS EXIF tags
        exif_dict["GPS"][piexif.GPSIFD.GPSLatitudeRef] = lat_ref.encode('utf-8')
        exif_dict["GPS"][piexif.GPSIFD.GPSLatitude] = ((lat_deg_int, 1), (lat_min_int, 1), (lat_sec, 100))
        exif_dict["GPS"][piexif.GPSIFD.GPSLongitudeRef] = lon_ref.encode('utf-8')
        exif_dict["GPS"][piexif.GPSIFD.GPSLongitude] = ((lon_deg_int, 1), (lon_min_int, 1), (lon_sec, 100))
        
        # Insert the modified EXIF back into the file
        exif_bytes = piexif.dump(exif_dict)
        piexif.insert(exif_bytes, dest_path)
        
        print(f"Successfully added GPS data to: {os.path.basename(src_path)}")
        return True
        
    except Exception as e:
        print(f"Error processing {os.path.basename(src_path)}: {str(e)}")
        return False

def process_folder(src_folder, dest_folder, gps_coords, recursive=False):
    """
    Process all JPEG files in the source folder and add GPS data.
    
    Args:
        src_folder (str): Source folder containing original photos
        dest_folder (str): Destination folder for modified photos
        gps_coords (tuple or str): GPS coordinates to add
        recursive (bool): Whether to process subfolders recursively
    
    Returns:
        tuple: (success_count, fail_count) - number of successfully processed and failed files
    """
    src_path = Path(src_folder)
    if not src_path.exists():
        raise FileNotFoundError(f"Source folder '{src_folder}' does not exist")
    
    os.makedirs(dest_folder, exist_ok=True)
    
    success_count = 0
    fail_count = 0
    
    # Get all files to process
    if recursive:
        files = list(src_path.glob('**/*.jpg')) + list(src_path.glob('**/*.jpeg'))
    else:
        files = list(src_path.glob('*.jpg')) + list(src_path.glob('*.jpeg'))
    
    total_files = len(files)
    if total_files == 0:
        print(f"No JPEG files found in {src_folder}")
        return 0, 0
    
    print(f"Found {total_files} JPEG files to process")
    
    for i, src_file in enumerate(files, 1):
        # Preserve relative path structure in destination
        rel_path = src_file.relative_to(src_path)
        dest_file = Path(dest_folder) / rel_path
        
        # Create parent directories if needed
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        
        print(f"Processing file {i}/{total_files}: {rel_path}")
        if add_gps_to_photo(str(src_file), str(dest_file), gps_coords):
            success_count += 1
        else:
            fail_count += 1
    
    return success_count, fail_count

def main():
    parser = argparse.ArgumentParser(description='Add GPS coordinates to JPEG images')
    parser.add_argument('--src', default='src', help='Source folder containing original photos')
    parser.add_argument('--dest', default='dest', help='Destination folder for modified photos')
    parser.add_argument('--coords', required=True, help='GPS coordinates (decimal or Google Maps format)')
    parser.add_argument('--recursive', action='store_true', help='Process subfolders recursively')
    
    args = parser.parse_args()
    
    try:
        success, fail = process_folder(args.src, args.dest, args.coords, args.recursive)
        print(f"\nSummary: {success} files processed successfully, {fail} files failed")
    except Exception as e:
        print(f"Error: {str(e)}")
        return 1
    
    return 0

if __name__ == "__main__":
    # When run as script, use command line arguments
    exit(main())
