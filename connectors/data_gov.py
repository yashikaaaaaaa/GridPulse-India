
import os
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv


# Load private configuration from the project's .env file
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

BASE_URL = os.getenv(
    "DATA_GOV_BASE_URL",
    "https://api.data.gov.in/resource/"
)

REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "30"))


class DataGovClient:
    """Connect to accessible Government of India data resources."""

    def __init__(self):
        self.api_key = os.getenv("DATA_GOV_API_KEY", "").strip()
        self.base_url = BASE_URL.rstrip("/") + "/"
        self.timeout = REQUEST_TIMEOUT

    def get_api_key(self):
        """Return the configured API key."""
        if not self.api_key:
            raise ValueError(
                "OGD API key is not configured. "
                "Add it to the project's .env file."
            )

        return self.api_key

    def fetch_resource(self, resource_id, limit=100, offset=0):
        """
        Fetch JSON records from a data.gov.in resource.

        resource_id: Unique resource identifier provided by OGD.
        limit: Maximum records requested in this response.
        offset: Starting record for pagination.
        """

        if not resource_id or not resource_id.strip():
            raise ValueError("Resource ID cannot be empty.")

        if limit < 1 or offset < 0:
            raise ValueError("Invalid limit or offset.")

        api_key = self.get_api_key()

        url = f"{self.base_url}{resource_id}"

        params = {
            "api-key": api_key,
            "format": "json",
            "limit": limit,
            "offset": offset
        }

        try:
            response = requests.get(
                url,
                params=params,
                timeout=self.timeout
            )

            if response.status_code == 403:
                raise RuntimeError(
                    "OGD rejected the API request. "
                    "Check your API key and resource access."
                )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise RuntimeError("Unexpected API response format.")

            return data

        except requests.RequestException as error:
            raise RuntimeError(
                f"Government API request failed: {error}"
            ) from error

    def download_public_file(self, url, destination):
        """
        Download a publicly accessible HTTPS dataset.

        The URL should come from a verified government
        catalogue or official government website.
        """

        parsed_url = urlparse(url)

        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise ValueError("A valid HTTPS download URL is required.")

        destination = Path(destination)

        if not destination.is_absolute():
            destination = PROJECT_ROOT / destination

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        try:
            response = requests.get(
                url,
                timeout=self.timeout,
                stream=True
            )

            response.raise_for_status()

            with destination.open("wb") as file:
                for chunk in response.iter_content(
                    chunk_size=8192
                ):
                    if chunk:
                        file.write(chunk)

            return destination

        except requests.RequestException as error:
            if destination.exists():
                destination.unlink()

            raise RuntimeError(
                f"Government file download failed: {error}"
            ) from error
