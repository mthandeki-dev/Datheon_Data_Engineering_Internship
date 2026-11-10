import csv
import json
import time
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

class AutonomousWebScraper:
    def __init__(self, base_url: str, min_records: int = 100):
        self.base_url = base_url
        self.min_records = min_records
        self.records = []
        self.session = self._init_session()

    def _init_session(self) -> requests.Session:
        session = requests.Session()
        retries = Retry(
            total=5,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"]
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })
        return session

    def parse_page(self, html_content: bytes) -> list:
        soup = BeautifulSoup(html_content, 'html.parser')
        products = soup.select('article.product_pod')
        extracted_items = []

        for item in products:
            try:
                # Title & Relative URL
                title_elem = item.h3.a
                title = title_elem.get('title', title_elem.text).strip()
                relative_url = title_elem.get('href', '')
                
                # Price
                price = item.find('p', class_='price_color').get_text(strip=True)
                
                # Availability status
                availability = item.find('p', class_='instock availability').get_text(strip=True)
                
                # Star rating (extract class like 'Three' from ['star-rating', 'Three'])
                rating_classes = item.find('p', class_='star-rating').get('class', [])
                rating = next((c for c in rating_classes if c != 'star-rating'), 'Unrated')

                extracted_items.append({
                    "title": title,
                    "price": price,
                    "availability": availability,
                    "rating": rating,
                    "link": f"https://books.toscrape.com/catalogue/{relative_url.replace('../', '')}"
                })
            except AttributeError as e:
                print(f"Skipping malformed record: {e}")
                continue

        return extracted_items

    def run(self):
        page = 1
        print(f"Starting autonomous scrape. Goal: >= {self.min_records} records.")

        while len(self.records) < self.min_records:
            url = f"{self.base_url}/catalogue/page-{page}.html"
            try:
                response = self.session.get(url, timeout=10)
                if response.status_code == 404:
                    print("Reached final page of pagination.")
                    break
                response.raise_for_status()
            except requests.RequestException as err:
                print(f"HTTP request failed on page {page}: {err}")
                break

            items = self.parse_page(response.content)
            if not items:
                print("No items found on page. Stopping.")
                break

            self.records.extend(items)
            print(f"Fetched Page {page} | Scraped: {len(items)} items | Total: {len(self.records)}")
            
            page += 1
            time.sleep(1.0) # Respectful delay between requests

        print(f"\nExtraction complete. Total records collected: {len(self.records)}")

    def export(self, filename: str = "books_dataset"):
        if not self.records:
            print("No records to export.")
            return

        # Export JSON
        json_filename = f"{filename}.json"
        with open(json_filename, "w", encoding="utf-8") as f:
            json.dump(self.records, f, indent=4, ensure_ascii=False)

        # Export CSV
        csv_filename = f"{filename}.csv"
        headers = self.records[0].keys()
        with open(csv_filename, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(self.records)

        print(f"Successfully generated files: '{json_filename}' & '{csv_filename}'")


if __name__ == "__main__":
    scraper = AutonomousWebScraper(base_url="https://books.toscrape.com", min_records=100)
    scraper.run()
    scraper.export()













