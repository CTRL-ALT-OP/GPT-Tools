import json
from tools.google_search import run as google_run
from tools.google_scholar_search import run as scholar_run
from tools.fetch_url_to_pdf import run as fetch_run

print("Google search sample:")
print(google_run("site:example.com test", max_results=2))

print("\nScholar search sample:")
print(scholar_run("machine learning test", max_results=2))

print("\nFetch PDF direct:")
print(fetch_run("https://example.com/file.pdf"))

print("\nFetch HTML->PDF (expect error if network/print issues):")
print(fetch_run("https://example.com"))
