"""Image downloader for Google Images search."""

import os
import time
import logging
import requests
import re
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus, unquote
from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO
from config import TEMP_FOLDER, MAX_IMAGES_TO_DOWNLOAD

logger = logging.getLogger(__name__)

MIN_IMAGE_SIZE = 256  # Minimum width and height in pixels


def _check_image_dimensions(image_data: bytes, min_size: int = MIN_IMAGE_SIZE) -> tuple[bool, tuple[int, int]]:
    """
    Check if image meets minimum size requirements.
    
    Args:
        image_data: Image file data as bytes
        min_size: Minimum width and height in pixels
    
    Returns:
        Tuple of (is_valid, (width, height))
    """
    try:
        img = Image.open(BytesIO(image_data))
        width, height = img.size
        is_valid = width >= min_size and height >= min_size
        return is_valid, (width, height)
    except Exception as e:
        logger.warning(f"Error checking image dimensions: {e}")
        return False, (0, 0)


def download_images_from_google(restaurant_name: str, food_item: str, output_folder: Path) -> list[Path]:
    """
    Download first N images from Google Images search.
    
    Args:
        restaurant_name: Name of the restaurant
        food_item: Food item to search for
        output_folder: Folder to save images to
    
    Returns:
        List of paths to downloaded images
    """
    search_query = f"{restaurant_name} {food_item}"
    logger.info(f"Searching Google Images for: {search_query}")
    
    downloaded_images = _download_with_selenium(search_query, output_folder, restaurant_name, food_item)
    
    if not downloaded_images:
        logger.error(f"Failed to download any images for {search_query}")
    
    return downloaded_images


def _safe_find_high_res_url(driver, max_wait: int = 5) -> Optional[str]:
    """
    Finds the high-res image in the side panel.
    Crucial Fix: Loops and waits for the 'src' to change from a Google thumbnail
    (encrypted-tbn0) to the actual external URL.
    """
    from selenium.webdriver.common.by import By
    
    selectors = [
        "img.sFlh5c", 
        "img.pT0Scc", 
        "img[data-noaft='1']",
        "div.tvh9oe img"
    ]
    
    end_time = time.time() + max_wait
    
    while time.time() < end_time:
        for selector in selectors:
            try:
                # Find all matching images, usually the last one is the active side panel
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                if not elements:
                    continue
                
                # Check the most likely candidate (usually the visible one)
                for img in elements:
                    if not img.is_displayed():
                        continue
                        
                    src = img.get_attribute('src')
                    
                    if not src or not src.startswith('http'):
                        continue
                        
                    # CRITICAL CHECK:
                    # If the URL contains 'encrypted-tbn', it is still the cached thumbnail.
                    # We want to wait for the real URL.
                    if 'encrypted-tbn' not in src and 'googleusercontent' not in src:
                        return src
                        
            except Exception:
                pass
        
        # Wait a bit before polling again
        time.sleep(0.5)
        
    # Fallback: If we timed out, return whatever we found (even if it's a thumbnail),
    # but log a warning.
    return None

def _download_with_selenium(search_query: str, output_folder: Path, restaurant_name: str, food_item: str) -> list[Path]:
    """
    Primary method using Selenium.
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        
        chrome_options = Options()
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--start-maximized')
        chrome_options.add_argument('--headless')
        
        try:
            driver = webdriver.Chrome(options=chrome_options)
        except Exception as e:
            logger.warning(f"Could not initialize Chrome driver: {e}")
            return []

        downloaded_images = []
        target_count = 6 

        try:
            encoded_query = quote_plus(search_query)
            search_url = f"https://www.google.com/search?q={encoded_query}&tbm=isch"
            logger.info(f"Navigating to: {search_url}")
            driver.get(search_url)

            # Handle Consent Banner
            try:
                time.sleep(1)
                consent_buttons = driver.find_elements(By.XPATH, "//button[contains(., 'Accept') or contains(., 'Agree') or contains(., 'Consent')]")
                if consent_buttons:
                    driver.execute_script("arguments[0].click();", consent_buttons[0])
                    time.sleep(2)
            except Exception:
                pass

            # Wait for grid
            wait = WebDriverWait(driver, 10)
            grid_selectors = "h3.ob5Hkd, div.isv-r, div[data-ri]"
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, grid_selectors)))
            time.sleep(1)

            for i in range(target_count):
                try:
                    # Re-find thumbnails to avoid stale elements
                    thumbnails = driver.find_elements(By.CSS_SELECTOR, grid_selectors)
                    if i >= len(thumbnails):
                        break

                    container = thumbnails[i]
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", container)
                    time.sleep(1) 

                    try:
                        clickable = container.find_element(By.CSS_SELECTOR, "div[role='button']")
                    except Exception:
                        try:
                            clickable = container.find_element(By.TAG_NAME, "a")
                        except Exception:
                            clickable = container

                    driver.execute_script("arguments[0].click();", clickable)
                    
                    # Use the new helper that explicitly waits for the HD URL
                    high_res_url = _safe_find_high_res_url(driver, max_wait=5)

                    if high_res_url:
                        logger.info(f"Found high-res URL for image {i+1}: {high_res_url[:50]}...")
                        
                        try:
                            # refere header to pass bot checks
                            headers = {
                                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                                'Referer': 'https://www.google.com/'
                            }
                            
                            img_response = requests.get(high_res_url, timeout=10, headers=headers)
                            img_response.raise_for_status()
                            image_data = img_response.content

                            is_valid, (w, h) = _check_image_dimensions(image_data)
                            if is_valid:
                                safe_name = f"{restaurant_name.replace(' ', '_')}_{food_item}_{i+1}.jpg"
                                image_path = output_folder / safe_name
                                
                                with open(image_path, 'wb') as f:
                                    f.write(image_data)
                                
                                downloaded_images.append(image_path)
                                logger.info(f"✓ Downloaded image {i+1}: {safe_name} ({w}x{h})")
                            else:
                                logger.warning(f"Image {i+1} too small ({w}x{h}), skipping.")
                        except Exception as e:
                            logger.warning(f"Failed to download URL for image {i+1}: {e}")
                    else:
                        logger.warning(f"Timeout waiting for high-res URL for image {i+1}")

                    # Close side panel
                    try:
                        driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
                        time.sleep(1)
                    except Exception:
                        pass

                except Exception as e:
                    logger.warning(f"Error processing thumbnail {i+1}: {e}")
                    continue

        except Exception as e:
            logger.error(f"Error during Selenium navigation: {e}")
        finally:
            try:
                driver.quit()
            except Exception:
                pass

        return downloaded_images

    except ImportError:
        return []
    except Exception as e:
        logger.error(f"Error with Selenium download: {e}")
        return []