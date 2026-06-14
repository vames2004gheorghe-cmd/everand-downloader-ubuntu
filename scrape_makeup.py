from playwright.sync_api import sync_playwright
import json
import time
import os

CATEGORY_URL = "https://makeup.md/categorys/244179/"
OUTPUT_FILE = "makeup_category_244179.json"


def extract_products(page):
    return page.evaluate("""
        () => {
            const products = [];

            // Try known makeup.md product card selectors first, then fall back to generics
            const candidateSelectors = [
                '.product-card',
                '.catalog-item',
                '.goods-item',
                '.product-item',
                'li.item',
                'article.product',
                '[class*="product-card"]',
                '[class*="catalog-item"]',
                '[class*="goods-item"]',
            ];

            let nodes = [];
            for (const sel of candidateSelectors) {
                const found = Array.from(document.querySelectorAll(sel));
                if (found.length >= 3) { nodes = found; break; }
            }

            // Last resort: every <a> that wraps an <img> and has a product-like href
            if (nodes.length === 0) {
                nodes = Array.from(document.querySelectorAll('a[href*="/products/"]'));
            }

            nodes.forEach(el => {
                const linkEl   = el.closest('a') || el.querySelector('a');
                const nameEl   = el.querySelector('[class*="name"], [class*="title"], h2, h3, h4');
                const priceEl  = el.querySelector('[class*="price"], [class*="cost"]');
                const brandEl  = el.querySelector('[class*="brand"]');
                const imgEl    = el.querySelector('img');

                const url = linkEl ? linkEl.href : '';
                const name = nameEl ? nameEl.textContent.trim() : '';
                const price = priceEl ? priceEl.textContent.trim().replace(/\\s+/g, ' ') : '';
                const brand = brandEl ? brandEl.textContent.trim() : '';
                const image = imgEl
                    ? (imgEl.getAttribute('data-src') || imgEl.getAttribute('data-lazy-src') || imgEl.src || '')
                    : '';

                if (url || name) {
                    products.push({ name, url, price, brand, image });
                }
            });

            return products;
        }
    """)


def get_next_page_url(page):
    return page.evaluate("""
        () => {
            const candidates = [
                'a[class*="next"]:not([disabled])',
                '.pagination a:last-of-type',
                'a[rel="next"]',
                '.pager .next a',
                'a[aria-label*="Next"]',
                'a[aria-label*="next"]',
                '.next-page a',
            ];
            for (const sel of candidates) {
                const el = document.querySelector(sel);
                if (el && el.href && !el.classList.contains('disabled')) return el.href;
            }
            return null;
        }
    """)


def scroll_to_load_all(page):
    """Scroll down gradually to trigger lazy-loading / infinite scroll."""
    prev_height = 0
    for _ in range(20):
        page.evaluate("window.scrollBy(0, window.innerHeight)")
        time.sleep(0.5)
        current_height = page.evaluate("document.body.scrollHeight")
        if current_height == prev_height:
            break
        prev_height = current_height
    page.evaluate("window.scrollTo(0, 0)")


def main():
    all_products = []
    seen_urls = set()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="ru-MD",
        )

        page = context.new_page()

        current_url = CATEGORY_URL
        page_num = 1

        while current_url:
            print(f"Scraping page {page_num}: {current_url}")

            try:
                page.goto(current_url, wait_until="networkidle", timeout=60000)
                time.sleep(2)
                scroll_to_load_all(page)
                time.sleep(1)

                products = extract_products(page)

                new_products = [p for p in products if p["url"] not in seen_urls]
                if not new_products:
                    print(f"  No new products on page {page_num}, stopping.")
                    break

                for p in new_products:
                    seen_urls.add(p["url"])
                all_products.extend(new_products)
                print(f"  +{len(new_products)} products (total: {len(all_products)})")

                next_url = get_next_page_url(page)
                if next_url and next_url != current_url:
                    current_url = next_url
                    page_num += 1
                else:
                    print("  No next page found — done.")
                    break

            except Exception as exc:
                print(f"  Error on page {page_num}: {exc}")
                break

        context.close()
        browser.close()

    with open(OUTPUT_FILE, "w", encoding="utf-8") as fh:
        json.dump(all_products, fh, ensure_ascii=False, indent=2)

    print(f"\nTotal products scraped: {len(all_products)}")
    print(f"Results saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
