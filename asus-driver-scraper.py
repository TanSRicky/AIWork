import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# Configure Headless Chrome
chrome_options = Options()
chrome_options.add_argument("--headless")  # Runs without opening a window
chrome_options.add_argument("--disable-gpu")

# Initialize Driver (Selenium 4.6+ handles chromedriver automatically)
driver = webdriver.Chrome(options=chrome_options)

url = "https://rog.asus.com/motherboards/rog-strix/rog-strix-x870-a-gaming-wifi/helpdesk_download/"

try:
    driver.get(url)
    wait = WebDriverWait(driver, 20)

    # 1. Wait for the OS selection dropdown and click it
    # Note: ASUS uses dynamic IDs; we target by the text or generic class
    os_dropdown = wait.until(EC.element_to_be_clickable((By.XPATH, "//div[contains(@class, 'select-os')]")))
    os_dropdown.click()

    # 2. Select 'Windows 11 64-bit'
    win11_option = wait.until(EC.element_to_be_clickable((By.XPATH, "//li[contains(text(), 'Windows 11 64-bit')]")))
    win11_option.click()

    # 3. Wait for the drivers to populate
    time.sleep(5)  # Brief pause for JS to render the list

    # 4. Extract Driver Info
    drivers = driver.find_elements(By.CLASS_NAME, "driver-item")  # Typical ASUS class name

    print(f"{'Driver Name':<30} | {'Version':<15} | {'Download Link'}")
    print("-" * 80)

    for item in drivers:
        name = item.find_element(By.CLASS_NAME, "title").text
        version = item.find_element(By.CLASS_NAME, "version").text
        link = item.find_element(By.TAG_NAME, "a").get_attribute("href")
        print(f"{name:<30} | {version:<15} | {link}")

finally:
    driver.quit()