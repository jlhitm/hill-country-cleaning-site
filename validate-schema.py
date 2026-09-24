#!/usr/bin/env python3
"""
Validate JSON-LD structured data in HCC site pages against Google's rich results requirements.
Run before pushing: python3 validate-schema.py
"""

import json
import re
import sys
from pathlib import Path

# Google-approved types for review snippet rich results (aggregateRating/Review)
REVIEW_SNIPPET_TYPES = {
    "Book", "Course", "CreativeWorkSeason", "CreativeWorkSeries", "Episode",
    "Event", "Game", "HowTo", "LearningResource", "LocalBusiness", "MediaObject",
    "Movie", "MusicPlaylist", "MusicRecording", "Organization", "Product",
    "Recipe", "SoftwareApplication",
}

# Required fields per schema type
REQUIRED_FIELDS = {
    "LocalBusiness": ["name", "address"],
    "FAQPage": ["mainEntity"],
    "AggregateRating": ["ratingValue"],
}

errors = []
warnings = []


def extract_jsonld(html_content, filepath):
    """Extract all JSON-LD blocks from HTML."""
    pattern = r'<script\s+type="application/ld\+json">\s*(.*?)\s*</script>'
    matches = re.findall(pattern, html_content, re.DOTALL)
    blocks = []
    for i, match in enumerate(matches):
        try:
            blocks.append(json.loads(match))
        except json.JSONDecodeError as e:
            errors.append(f"  {filepath}: JSON-LD block {i+1} has invalid JSON: {e}")
    return blocks


def get_types(schema):
    """Get the @type as a set, handling both string and array forms."""
    t = schema.get("@type", "")
    if isinstance(t, list):
        return set(t)
    return {t}


def check_aggregate_rating(schema, types, filepath):
    """Ensure aggregateRating is only on Google-approved types."""
    if "aggregateRating" in schema:
        approved = types & REVIEW_SNIPPET_TYPES
        if not approved:
            errors.append(
                f"  {filepath}: aggregateRating on @type {types} — not approved for review snippets. "
                f"Add one of: {', '.join(sorted(REVIEW_SNIPPET_TYPES & {'LocalBusiness', 'Organization', 'Product'}))}"
            )
        rating = schema["aggregateRating"]
        if "ratingValue" not in rating:
            errors.append(f"  {filepath}: aggregateRating missing required 'ratingValue'")
        if "ratingCount" not in rating and "reviewCount" not in rating:
            warnings.append(f"  {filepath}: aggregateRating missing 'ratingCount' or 'reviewCount' (recommended)")


def check_faq(schema, filepath):
    """Validate FAQPage structure."""
    main = schema.get("mainEntity", [])
    if not main:
        errors.append(f"  {filepath}: FAQPage has empty mainEntity")
        return
    for i, q in enumerate(main):
        if q.get("@type") != "Question":
            errors.append(f"  {filepath}: FAQ item {i+1} @type should be 'Question', got '{q.get('@type')}'")
        if "name" not in q:
            errors.append(f"  {filepath}: FAQ item {i+1} missing 'name' (the question text)")
        answer = q.get("acceptedAnswer", {})
        if "text" not in answer:
            errors.append(f"  {filepath}: FAQ item {i+1} acceptedAnswer missing 'text'")


def check_local_business(schema, types, filepath):
    """Validate LocalBusiness / HouseCleaning fields."""
    if not types & {"LocalBusiness", "HouseCleaning", "CleaningBusiness"}:
        return
    for field in ["name", "telephone"]:
        if field not in schema:
            warnings.append(f"  {filepath}: LocalBusiness missing recommended '{field}'")
    if "address" not in schema:
        errors.append(f"  {filepath}: LocalBusiness missing required 'address'")


def validate_file(filepath):
    """Validate all JSON-LD in a single HTML file."""
    content = filepath.read_text()
    blocks = extract_jsonld(content, filepath.name)

    if not blocks:
        warnings.append(f"  {filepath.name}: No JSON-LD structured data found")
        return

    for schema in blocks:
        types = get_types(schema)

        check_aggregate_rating(schema, types, filepath.name)
        check_local_business(schema, types, filepath.name)

        if "FAQPage" in types:
            check_faq(schema, filepath.name)


def main():
    site_dir = Path(__file__).parent
    html_files = sorted(site_dir.glob("*.html"))

    if not html_files:
        print("No HTML files found.")
        sys.exit(1)

    print(f"Validating {len(html_files)} pages...\n")

    for f in html_files:
        validate_file(f)

    if errors:
        print("ERRORS (will break rich results):")
        for e in errors:
            print(f"  ✗ {e}")
        print()

    if warnings:
        print("WARNINGS (recommended fixes):")
        for w in warnings:
            print(f"  ⚠ {w}")
        print()

    if not errors and not warnings:
        print("✓ All pages passed validation.\n")

    if errors:
        print(f"RESULT: {len(errors)} error(s), {len(warnings)} warning(s) — FIX BEFORE PUSHING")
        sys.exit(1)
    else:
        print(f"RESULT: 0 errors, {len(warnings)} warning(s) — OK to push")
        sys.exit(0)


if __name__ == "__main__":
    main()
