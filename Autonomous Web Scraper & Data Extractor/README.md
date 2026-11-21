# Autonomous Web Scraper & Data Extractor

A Python-based autonomous web scraper that collects book data from [books.toscrape.com](https://books.toscrape.com), extracting titles, prices, availability, star ratings, and direct links. The scraped data is exported to both **JSON** and **CSV** formats for downstream use.

---

## What is Web Scraping?

Web scraping is the automated process of extracting structured data from websites. Rather than manually copying information from a web page, a scraper sends an HTTP request to a URL, retrieves the raw HTML response, and then parses that HTML to pull out the specific pieces of data you care about.

At a high level, the two-step process looks like this:

```
1. Fetch  →  Send an HTTP GET request to a URL and receive the HTML document as a response.
2. Parse  →  Walk the HTML document's tree structure to locate and extract the target data fields.
```

Web scraping is widely used in data engineering pipelines, price monitoring, research datasets, competitive analysis, and content aggregation.

---

## Project Structure

```
Autonomous Web Scraper & Data Extractor/
├── web_scraper.py        # Main scraper script
├── books_dataset.json    # Exported data (JSON)
├── books_dataset.csv     # Exported data (CSV)
└── README.md
```

---

## How the Script Works

The scraper is implemented as a single class, `AutonomousWebScraper`, with three core responsibilities: **session management**, **HTML parsing**, and **pagination + export**.

### 1. Session Initialisation (`_init_session`)

Before any HTTP calls are made, the scraper configures a `requests.Session` with two important settings:

**Retry logic** — using `urllib3`'s `Retry` utility, the session is configured to automatically retry failed requests up to 5 times. It retries on HTTP status codes that indicate transient server-side failures (429 Too Many Requests, 500, 502, 503, 504) and applies an exponential backoff between attempts (`backoff_factor=1` means waits of 1 s, 2 s, 4 s, …).

**Browser-like headers** — the session sets a `User-Agent` header that mimics a real Chrome browser and an `Accept` header for HTML content. Many servers reject requests that arrive with Python's default user-agent string; presenting a realistic browser signature avoids being blocked outright.

### 2. HTTP Requests with the `requests` Library

The `requests` library is the industry-standard Python tool for making HTTP calls. Rather than working with raw sockets or Python's lower-level `urllib`, `requests` provides a clean, readable API.

Inside `run()`, the scraper loops through paginated catalogue URLs:

```python
url = f"{self.base_url}/catalogue/page-{page}.html"
response = self.session.get(url, timeout=10)
```

- `session.get(url, timeout=10)` sends an HTTP **GET** request to the constructed URL and waits up to 10 seconds for a response.
- The server replies with an HTTP status code and the full HTML body of the page.
- A `404 Not Found` response signals that pagination has ended — the scraper detects this and stops gracefully.
- `response.raise_for_status()` raises an exception for any other non-2xx response code, which is caught by the `except requests.RequestException` block to handle unexpected errors cleanly.
- `response.content` returns the raw bytes of the HTML body, which is passed directly to the parser.

### 3. HTML Parsing with BeautifulSoup

Once the raw HTML bytes arrive, `BeautifulSoup` from the `bs4` library takes over inside `parse_page()`.

```python
soup = BeautifulSoup(html_content, 'html.parser')
```

BeautifulSoup parses the raw HTML string into a navigable **parse tree** — a Python object that mirrors the nested structure of HTML elements. You can then search this tree using CSS selectors, tag names, and attribute filters rather than fragile string manipulation or regular expressions.

For each page, the scraper selects every book listing:

```python
products = soup.select('article.product_pod')
```

This CSS selector targets every `<article>` element with the class `product_pod`, which is the HTML container Books to Scrape uses for each individual book card.

For each book, BeautifulSoup extracts:

| Field | HTML Source | Method Used |
|---|---|---|
| `title` | `<a title="...">` inside `<h3>` | `.get('title')` attribute |
| `price` | `<p class="price_color">` | `.get_text(strip=True)` |
| `availability` | `<p class="instock availability">` | `.get_text(strip=True)` |
| `rating` | CSS class on `<p class="star-rating Three">` | `.get('class')` list parsing |
| `link` | `href` on the title anchor tag | String concatenation with the base URL |

The star rating is stored as a word class (e.g., `"Three"`, `"Five"`) in the HTML rather than a number. BeautifulSoup reads the full list of CSS classes on the rating element, then filters out the base `"star-rating"` class to leave only the word representing the numeric rating.

If any element is missing or malformed (an `AttributeError`), that record is skipped with a printed warning rather than crashing the entire run.

### 4. Autonomous Pagination

The `run()` method drives the scraper autonomously. It continues fetching pages in a `while` loop until one of three exit conditions is met:

- The collected record count reaches or exceeds `min_records` (default: 100).
- A `404` response indicates there are no more pages.
- An HTTP error or empty page is encountered.

This design means the scraper self-terminates without needing a hard-coded page count — it adapts to however many pages the site currently has.

### 5. Polite Crawling with `time.sleep`

```python
time.sleep(1.0)
```

Python's built-in `time` module is used to introduce a **1-second delay between every page request**. This is a standard courtesy in web scraping:

- It avoids overwhelming the target server with rapid-fire requests.
- It mimics more natural, human-paced browsing behaviour.
- It significantly reduces the risk of the scraper's IP being rate-limited or blocked.

### 6. Export with `json` and `csv`

Once all records are collected, the `export()` method writes the data in two formats using Python's standard library:

- **`json`** — `json.dump()` serialises the list of record dictionaries into a prettily indented `.json` file. `ensure_ascii=False` preserves any non-ASCII characters (e.g., accented letters in titles) rather than escaping them.
- **`csv`** — `csv.DictWriter` writes the records as a flat spreadsheet, automatically using the dictionary keys as column headers. This format is immediately compatible with Excel, Google Sheets, pandas, and most BI tools.

---

## Libraries Used

| Library | Type | Role |
|---|---|---|
| `requests` | Third-party | Sends HTTP GET requests and manages the session |
| `bs4` (BeautifulSoup) | Third-party | Parses raw HTML into a searchable tree |
| `urllib3` | Third-party (dependency of requests) | Provides the `Retry` utility for resilient HTTP calls |
| `time` | Standard library | Introduces polite delays between page requests |
| `json` | Standard library | Serialises extracted data to a `.json` file |
| `csv` | Standard library | Serialises extracted data to a `.csv` file |

---

## Use Case: Building a Book Price Comparison Dataset

Imagine you are a data engineer at an e-commerce analytics company. Your team needs a clean, structured dataset of book titles, prices, and ratings to train a recommendation model and to monitor pricing trends over time.

Manually visiting hundreds of pages and copying data into a spreadsheet would take hours and introduce human error. This scraper automates that entire pipeline in under two minutes:

1. Run `python web_scraper.py`.
2. The scraper autonomously collects at least 100 book records across as many catalogue pages as needed.
3. It exports `books_dataset.json` (for ingestion into a document store or API) and `books_dataset.csv` (for loading into pandas, a SQL database, or a BI dashboard).
4. The exported CSV can be loaded directly into a tool like Power BI or Tableau to visualise rating distributions and price ranges across categories.
5. By scheduling the script to run on a recurring basis, your team can track price changes over time and feed the delta into an alerting pipeline.

This pattern — fetch, parse, structure, export — is the foundation of most real-world data ingestion pipelines that source data from the public web.

---

## Running the Scraper

**Prerequisites**

```bash
pip install requests beautifulsoup4
```

**Run**

```bash
python web_scraper.py
```

The script will print progress to the console as it scrapes each page, then confirm the output filenames when done.

**Configuration**

You can adjust the target URL and minimum record count directly in `__main__`:

```python
scraper = AutonomousWebScraper(base_url="https://books.toscrape.com", min_records=100)
```

Increase `min_records` to collect more data (the site has 1,000 books across 50 pages).
