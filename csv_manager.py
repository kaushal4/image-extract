"""CSV manager for writing image paths."""

import csv
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


def write_image_path(csv_path: Path, image_path: Path):
    """
    Write image path to CSV file, flushing/overwriting the file each time.
    
    Args:
        csv_path: Path to the CSV file
        image_path: Path to the image file to write
    """
    try:
        # Overwrite the CSV file with just this entry
        with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            # Write header
            writer.writerow(['image_path'])
            # Write the image path
            writer.writerow([str(image_path)])
        logger.info(f"Wrote image path to CSV: {image_path}")
    except Exception as e:
        logger.error(f"Error writing to CSV: {e}")
        raise

