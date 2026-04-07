#!/usr/bin/env python3
"""
Extract YAML metadata from development requirement document

This script extracts YAML frontmatter from markdown files and validates
required fields for Ascend C operator project creation.
"""

import sys
import re
import json
from pathlib import Path


def extract_yaml_frontmatter(file_path):
    """
    Extract YAML frontmatter from a markdown file
    
    Args:
        file_path: Path to the markdown file
    
    Returns:
        dict: Parsed YAML metadata
        
    Raises:
        ValueError: If YAML frontmatter is not found or invalid
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Match YAML frontmatter between --- markers
    pattern = r'^---\s*\n(.*?)\n---\s*\n'
    match = re.match(pattern, content, re.DOTALL)
    
    if not match:
        raise ValueError(f"No YAML frontmatter found in {file_path}")
    
    yaml_content = match.group(1)
    
    # Parse YAML (simple key-value pairs)
    metadata = {}
    for line in yaml_content.split('\n'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        
        if ':' not in line:
            continue
        
        key, value = line.split(':', 1)
        key = key.strip()
        value = value.strip()
        
        # Remove quotes if present
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        elif value.startswith("'") and value.endswith("'"):
            value = value[1:-1]
        
        metadata[key] = value
    
    return metadata


def validate_required_fields(metadata):
    """
    Validate that all required fields are present
    
    Args:
        metadata: Parsed metadata dictionary
    
    Returns:
        bool: True if all required fields present
        
    Raises:
        ValueError: If required fields are missing
    """
    required_fields = ['requirement_name', 'project_name', 'ops_name', 'description']
    missing_fields = [f for f in required_fields if f not in metadata or not metadata[f]]
    
    if missing_fields:
        raise ValueError(f"Missing required fields: {', '.join(missing_fields)}")
    
    return True


def extract_metadata(file_path):
    """
    Main function to extract and validate metadata
    
    Args:
        file_path: Path to the development requirement document
    
    Returns:
        dict: Validated metadata with defaults
    """
    # Extract YAML frontmatter
    metadata = extract_yaml_frontmatter(file_path)
    
    # Validate required fields
    validate_required_fields(metadata)
    
    # Add default values for optional fields (if needed in future)
    # Currently no optional fields
    
    return metadata


def main():
    """CLI entry point"""
    if len(sys.argv) != 2:
        print("Usage: python extract_metadata.py <requirement_doc.md>")
        sys.exit(1)
    
    file_path = sys.argv[1]
    
    try:
        metadata = extract_metadata(file_path)
        
        # Output as JSON
        print(json.dumps(metadata, indent=2, ensure_ascii=False))
        
    except FileNotFoundError:
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
