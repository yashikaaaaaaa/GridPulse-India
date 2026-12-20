import requests
from bs4 import BeautifulSoup

URL = "https://npp.gov.in/publishedReports"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    )
}

response = requests.get(URL, headers=headers, timeout=45)
response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")

for title in [
    "Daily Generation Reports",
    "Monthly Reports ACTUAL"
]:
    print("\n" + "=" * 75)
    print("REPORT:", title)
    print("=" * 75)

    matches = []

    for tag in soup.find_all(True):
        text = tag.get_text(" ", strip=True)

        if title.casefold() in text.casefold():
            if text and len(text) < 1500:
                matches.append(tag)

    matches.sort(
        key=lambda tag: len(tag.get_text(" ", strip=True))
    )

    if not matches:
        print("No matching title found in the downloaded HTML.")
        continue

    for index, node in enumerate(matches[:3], start=1):
        print(f"\nMATCH {index}")
        print("Tag:", node.name)
        print("Text:", node.get_text(" ", strip=True)[:350])

        ancestor = node

        for level in range(5):
            if ancestor is None:
                break

            print(f"\nANCESTOR LEVEL {level}")
            print("Tag:", ancestor.name)
            print("ID:", ancestor.get("id"))
            print("Class:", ancestor.get("class"))
            print("Text:", ancestor.get_text(" ", strip=True)[:350])

            for link in ancestor.find_all("a"):
                print(
                    "LINK:",
                    link.get_text(" ", strip=True)[:100],
                    "| href:", link.get("href"),
                    "| onclick:", link.get("onclick")
                )

            ancestor = ancestor.parent