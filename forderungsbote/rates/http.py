"""One GET of the text a provider reads, only from the address it names: no redirect is followed, and an answer larger
than MAX_BYTES or slower than DEADLINE is given up. One attempt per run; the next run is the retry. It sends nothing of
the site. requests is the HTTP library Frappe installs; the tests of the site cover this module."""

import time

from forderungsbote.rates import Unreachable

# Seconds to connect and to wait for data, seconds for the whole answer, and its largest size: the series of the base
# rate has about 9 kB.
TIMEOUT = (10, 30)
DEADLINE = 60
MAX_BYTES = 2_000_000
CHUNK = 64 * 1024


def get_text(url: str) -> str:
	import requests

	started = time.monotonic()
	try:
		with requests.get(
			url, timeout=TIMEOUT, allow_redirects=False, stream=True, headers={"Accept": "text/csv"}
		) as response:
			if response.status_code != 200:
				raise Unreachable(f"HTTP {response.status_code}")
			body = bytearray()
			for chunk in response.iter_content(chunk_size=CHUNK):
				body += chunk
				if len(body) > MAX_BYTES:
					raise Unreachable(f"more than {MAX_BYTES} bytes")
				if time.monotonic() - started > DEADLINE:
					raise Unreachable(f"more than {DEADLINE} seconds")
		return body.decode("utf-8-sig")
	except requests.RequestException as error:
		raise Unreachable(type(error).__name__) from error
	except UnicodeDecodeError as error:
		raise Unreachable("not UTF-8") from error
