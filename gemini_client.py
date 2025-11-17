"""Gemini API client with rate limiting."""

import time
import logging
from pathlib import Path
import google.generativeai as genai
from config import (
    GEMINI_API_KEY,
    GEMINI_FLASH_LITE_MODEL,
    GEMINI_FLASH_LITE_PREVIEW_MODEL,
    RATE_LIMIT_CALLS_PER_MINUTE,
)

logger = logging.getLogger(__name__)

# Initialize Gemini API
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
else:
    logger.warning("GEMINI_API_KEY not set. Please set it in environment or config.")


class RateLimiter:
    """Rate limiter for API calls using a sliding window approach."""
    
    def __init__(self, max_calls_per_window: int, window_seconds: float):
        self.max_calls_per_window = max_calls_per_window
        self.window_seconds = window_seconds
        self.call_timestamps = {}  # model_name -> list of timestamps
    
    def wait_if_needed(self, model_name: str):
        """Wait if needed to respect rate limits using sliding window."""
        current_time = time.time()
        
        # Initialize list for this model if it doesn't exist
        if model_name not in self.call_timestamps:
            self.call_timestamps[model_name] = []
        
        # Clean up timestamps older than the window
        cutoff_time = current_time - self.window_seconds
        self.call_timestamps[model_name] = [
            ts for ts in self.call_timestamps[model_name] 
            if ts > cutoff_time
        ]
        
        # Check if we've reached the limit
        if len(self.call_timestamps[model_name]) >= self.max_calls_per_window:
            # Calculate wait time until the oldest timestamp expires
            oldest_timestamp = min(self.call_timestamps[model_name])
            wait_time = (oldest_timestamp + self.window_seconds) - current_time
            
            if wait_time > 0:
                logger.debug(
                    f"Rate limiting: waiting {wait_time:.2f} seconds for {model_name} "
                    f"({len(self.call_timestamps[model_name])}/{self.max_calls_per_window} calls in window)"
                )
                time.sleep(wait_time)
                # Clean up again after waiting
                current_time = time.time()
                cutoff_time = current_time - self.window_seconds
                self.call_timestamps[model_name] = [
                    ts for ts in self.call_timestamps[model_name] 
                    if ts > cutoff_time
                ]
        
        # Add current timestamp
        self.call_timestamps[model_name].append(time.time())


# Global rate limiters for each model
rate_limiter_flash_lite = RateLimiter(RATE_LIMIT_CALLS_PER_MINUTE, 60.0)
rate_limiter_flash_lite_preview = RateLimiter(RATE_LIMIT_CALLS_PER_MINUTE, 60.0)


def check_image_properties(
    image_path: Path,
    properties_prompt: str,
    model_name: str = GEMINI_FLASH_LITE_MODEL
) -> str:
    """
    Check if an image meets certain properties using Gemini API.
    
    Args:
        image_path: Path to the image file
        properties_prompt: Dynamic prompt describing the properties to check
        model_name: Name of the Gemini model to use
    
    Returns:
        "yes" if properties are met, "no" otherwise
    """
    try:
        # Apply rate limiting
        if model_name == GEMINI_FLASH_LITE_MODEL:
            rate_limiter_flash_lite.wait_if_needed(model_name)
        else:
            rate_limiter_flash_lite_preview.wait_if_needed(model_name)
        
        # Load the model
        model = genai.GenerativeModel(model_name)
        
        # Load the image
        image_data = genai.upload_file(str(image_path))
        
        # Create the prompt
        full_prompt = f"""Analyze this image and check if it meets the following properties:
{properties_prompt}

Respond with only "yes" if the properties are met, or "no" if they are not met. Do not include any other text."""
        
        # Generate response
        response = model.generate_content([full_prompt, image_data])
        
        # Clean up uploaded file
        try:
            genai.delete_file(image_data.name)
        except Exception as cleanup_error:
            logger.warning(f"Could not delete uploaded file: {cleanup_error}")
        
        # Parse response
        if not response or not hasattr(response, 'text'):
            logger.warning(f"Empty or invalid response from {model_name}")
            return "no"
        
        result = response.text.strip().lower()
        if "yes" in result:
            logger.info(f"Image {image_path.name} meets properties (model: {model_name})")
            return "yes"
        else:
            logger.info(f"Image {image_path.name} does not meet properties (model: {model_name})")
            return "no"
            
    except Exception as e:
        logger.error(f"Error checking image properties with {model_name}: {e}", exc_info=True)
        return "no"

