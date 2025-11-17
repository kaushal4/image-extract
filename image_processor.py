"""Image processor for validating and moving images."""

import logging
import shutil
from pathlib import Path
from typing import Optional
from PIL import Image
from gemini_client import (
    check_image_properties,
    GEMINI_FLASH_LITE_MODEL,
    GEMINI_FLASH_LITE_PREVIEW_MODEL,
)
from config import VALID_IMAGES_FOLDER, IMAGES_PER_MODEL

logger = logging.getLogger(__name__)


def validate_image_file(image_path: Path) -> bool:
    """
    Validate that an image file exists and is a valid image.
    
    Args:
        image_path: Path to the image file
    
    Returns:
        True if image is valid, False otherwise
    """
    try:
        if not image_path.exists():
            logger.warning(f"Image file does not exist: {image_path}")
            return False
        
        # Try to open and verify it's a valid image
        with Image.open(image_path) as img:
            img.verify()
        return True
    except Exception as e:
        logger.warning(f"Invalid image file {image_path}: {e}")
        return False


def process_images(
    image_paths: list[Path],
    properties_prompt: str,
    restaurant_name: str
) -> Optional[Path]:
    """
    Process images serially, checking properties with Gemini API.
    
    Args:
        image_paths: List of paths to images to process
        properties_prompt: Dynamic prompt describing properties to check
        restaurant_name: Name of the restaurant (for logging)
    
    Returns:
        Path to the first valid image, or None if none are valid
    """
    if not image_paths:
        logger.warning(f"No images to process for {restaurant_name}")
        return None
    
    # Process first 3 images with flash-lite
    first_batch = image_paths[:IMAGES_PER_MODEL]
    logger.info(f"Processing first {len(first_batch)} images with {GEMINI_FLASH_LITE_MODEL}")
    
    for image_path in first_batch:
        try:
            # Validate image file first
            if not validate_image_file(image_path):
                logger.warning(f"Skipping invalid image: {image_path}")
                continue
            
            result = check_image_properties(
                image_path,
                properties_prompt,
                GEMINI_FLASH_LITE_MODEL
            )
            
            if result == "yes":
                # Move image to valid_images folder
                valid_image_path = move_to_valid_folder(image_path, restaurant_name)
                logger.info(f"Found valid image for {restaurant_name}: {valid_image_path}")
                return valid_image_path
                
        except Exception as e:
            logger.error(f"Error processing image {image_path}: {e}")
            continue
    
    # Process next 3 images with flash-lite-preview
    second_batch = image_paths[IMAGES_PER_MODEL:IMAGES_PER_MODEL * 2]
    logger.info(f"Processing next {len(second_batch)} images with {GEMINI_FLASH_LITE_PREVIEW_MODEL}")
    
    for image_path in second_batch:
        try:
            # Validate image file first
            if not validate_image_file(image_path):
                logger.warning(f"Skipping invalid image: {image_path}")
                continue
            
            result = check_image_properties(
                image_path,
                properties_prompt,
                GEMINI_FLASH_LITE_PREVIEW_MODEL
            )
            
            if result == "yes":
                # Move image to valid_images folder
                valid_image_path = move_to_valid_folder(image_path, restaurant_name)
                logger.info(f"Found valid image for {restaurant_name}: {valid_image_path}")
                return valid_image_path
                
        except Exception as e:
            logger.error(f"Error processing image {image_path}: {e}")
            continue
    
    logger.warning(f"No valid images found for {restaurant_name} out of {len(image_paths)} images")
    return None


def move_to_valid_folder(image_path: Path, restaurant_name: str) -> Path:
    """
    Move image to valid_images folder.
    
    Args:
        image_path: Path to the image to move
        restaurant_name: Name of the restaurant (for naming)
    
    Returns:
        New path of the moved image
    """
    # Create a unique filename
    safe_restaurant_name = restaurant_name.replace(' ', '_').replace('/', '_')
    new_filename = f"{safe_restaurant_name}_{image_path.name}"
    destination = VALID_IMAGES_FOLDER / new_filename
    
    # Move the file
    shutil.move(str(image_path), str(destination))
    logger.info(f"Moved image from {image_path} to {destination}")
    
    return destination

