"""White-box test case generator CLI.

Usage:
    python run.py --extra_rules <path> --parsed_info <path> --output_dir <dir> \\
                  [--coverage low|medium|high] [--seed N]
"""
from engine.pipeline import main

if __name__ == "__main__":
    main()
