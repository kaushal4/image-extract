"""Main script for restaurant image extraction system."""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Optional

from config import TEMP_FOLDER
from image_downloader import download_images_from_google
from image_processor import process_images
from csv_manager import write_image_path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('image_extraction.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


def process_single_restaurant(
    restaurant_name: str,
    food_item: str,
    properties_prompt: str
) -> bool:
    """
    Process a single restaurant.
    
    Args:
        restaurant_name: Name of the restaurant
        food_item: Food item to search for
        properties_prompt: Dynamic prompt for property checking
    
    Returns:
        True if a valid image was found, False otherwise
    """
    logger.info(f"Processing restaurant: {restaurant_name}")
    
    try:
        # Download images
        downloaded_images = download_images_from_google(
            restaurant_name,
            food_item,
            TEMP_FOLDER
        )
        
        if not downloaded_images:
            logger.warning(f"No images downloaded for {restaurant_name}")
            return False
        
        # Process images
        valid_image_path = process_images(
            downloaded_images,
            properties_prompt,
            restaurant_name
        )
        
        if valid_image_path:
            # Write to CSV (flushes on each write)
            from config import OUTPUT_CSV
            write_image_path(OUTPUT_CSV, valid_image_path)
            logger.info(f"Successfully processed {restaurant_name}")
            return True
        else:
            logger.info(f"No valid image found for {restaurant_name}")
            return False
            
    except Exception as e:
        logger.error(f"Error processing restaurant {restaurant_name}: {e}")
        return False
    
    finally:
        # Clean up temp folder
        cleanup_temp_folder()


def cleanup_temp_folder():
    """Clean up temporary images."""
    try:
        for file in TEMP_FOLDER.glob("*"):
            if file.is_file():
                file.unlink()
        logger.debug("Cleaned up temp folder")
    except Exception as e:
        logger.warning(f"Error cleaning up temp folder: {e}")


def process_from_json(
    json_path: Path,
    food_item: str,
    properties_prompt: str
):
    """
    Process all restaurants from a JSON array.
    
    Args:
        json_path: Path to JSON file containing restaurant names
        food_item: Food item to search for
        properties_prompt: Dynamic prompt for property checking
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            restaurants = json.load(f)
        
        if not isinstance(restaurants, list):
            logger.error("JSON file must contain an array of restaurant names")
            return
        
        logger.info(f"Processing {len(restaurants)} restaurants from {json_path}")
        
        success_count = 0
        for restaurant in restaurants:
            # Handle both string and object formats
            if isinstance(restaurant, str):
                restaurant_name = restaurant
            elif isinstance(restaurant, dict) and 'name' in restaurant:
                restaurant_name = restaurant['name']
            else:
                logger.warning(f"Invalid restaurant entry: {restaurant}")
                continue
            
            if process_single_restaurant(restaurant_name, food_item, properties_prompt):
                success_count += 1
        
        logger.info(f"Processing complete. {success_count}/{len(restaurants)} restaurants had valid images.")
        
    except FileNotFoundError:
        logger.error(f"JSON file not found: {json_path}")
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON file: {e}")
    except Exception as e:
        logger.error(f"Error processing JSON file: {e}")


def load_config_from_json(json_path: Path) -> dict:
    """
    Load configuration from a JSON file.
    
    Args:
        json_path: Path to JSON configuration file
    
    Returns:
        Dictionary containing configuration parameters
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        if not isinstance(config, dict):
            logger.error("JSON config file must contain a JSON object")
            return {}
        
        logger.info(f"Loaded configuration from {json_path}")
        return config
        
    except FileNotFoundError:
        logger.error(f"Config file not found: {json_path}")
        return {}
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in config file: {e}")
        return {}
    except Exception as e:
        logger.error(f"Error loading config file: {e}")
        return {}


def apply_config_overrides(config: dict):
    """
    Apply configuration overrides to config module.
    
    Args:
        config: Dictionary containing configuration overrides
    """
    from config import MAX_IMAGES_TO_DOWNLOAD, IMAGES_PER_MODEL, OUTPUT_CSV
    
    if 'max_images_to_download' in config:
        import config as config_module
        config_module.MAX_IMAGES_TO_DOWNLOAD = int(config['max_images_to_download'])
        logger.info(f"Overriding MAX_IMAGES_TO_DOWNLOAD: {config_module.MAX_IMAGES_TO_DOWNLOAD}")
    
    if 'images_per_model' in config:
        import config as config_module
        config_module.IMAGES_PER_MODEL = int(config['images_per_model'])
        logger.info(f"Overriding IMAGES_PER_MODEL: {config_module.IMAGES_PER_MODEL}")
    
    if 'output_csv' in config:
        import config as config_module
        config_module.OUTPUT_CSV = Path(config['output_csv'])
        logger.info(f"Overriding OUTPUT_CSV: {config_module.OUTPUT_CSV}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Restaurant Image Extraction System"
    )
    
    # Configuration file option
    parser.add_argument(
        '--config',
        type=str,
        help='Path to JSON configuration file (overrides command-line arguments)'
    )
    
    # Manual mode: single restaurant
    parser.add_argument(
        '--restaurant',
        type=str,
        help='Restaurant name (for manual mode)'
    )
    
    # Automatic mode: JSON file
    parser.add_argument(
        '--input',
        type=str,
        help='Path to JSON file containing restaurant names (for automatic mode)'
    )
    
    # Required arguments (can be overridden by config file)
    parser.add_argument(
        '--food-item',
        type=str,
        help='Food item to search for (e.g., "pizza")'
    )
    
    parser.add_argument(
        '--properties',
        type=str,
        help='Dynamic prompt describing properties to check (e.g., "Check if image shows pizza with visible toppings")'
    )
    
    args = parser.parse_args()
    
    # Load config from JSON file if provided
    config = {}
    if args.config:
        config_path = Path(args.config)
        if not config_path.exists():
            logger.error(f"Config file not found: {config_path}")
            sys.exit(1)
        config = load_config_from_json(config_path)
        if not config:
            sys.exit(1)
    
    # Merge config file with command-line arguments (config file takes precedence)
    food_item = config.get('food_item') or args.food_item
    properties = config.get('properties') or args.properties
    restaurant = config.get('restaurant') or args.restaurant
    input_file = config.get('input') or args.input
    
    # Validate required arguments
    if not food_item:
        logger.error("food_item must be provided either via --food-item or in config file")
        parser.print_help()
        sys.exit(1)
    
    if not properties:
        logger.error("properties must be provided either via --properties or in config file")
        parser.print_help()
        sys.exit(1)
    
    if not restaurant and not input_file:
        logger.error("Either restaurant or input must be provided (via command-line or config file)")
        parser.print_help()
        sys.exit(1)
    
    if restaurant and input_file:
        logger.error("Cannot use both restaurant and input. Choose one mode.")
        parser.print_help()
        sys.exit(1)
    
    # Apply configuration overrides
    apply_config_overrides(config)
    
    # Check API key
    from config import GEMINI_API_KEY
    if not GEMINI_API_KEY:
        logger.error("GEMINI_API_KEY not set. Please set it as an environment variable or in config.py")
        sys.exit(1)
    
    # Process based on mode
    if restaurant:
        # Manual mode
        logger.info("Running in manual mode")
        process_single_restaurant(restaurant, food_item, properties)
    else:
        # Automatic mode
        logger.info("Running in automatic mode")
        json_path = Path(input_file)
        if not json_path.exists():
            logger.error(f"JSON file not found: {json_path}")
            sys.exit(1)
        process_from_json(json_path, food_item, properties)


if __name__ == "__main__":
    main()

