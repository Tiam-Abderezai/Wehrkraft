from __future__ import annotations

from setuptools import find_packages, setup

setup(
    name="wehrkraft",
    version="0.1.0",
    description="Interactive CLI launcher for Wehrkraft Python scripts.",
    python_requires=">=3.9",
    packages=find_packages(include=["wehrkraft", "wehrkraft.*"]),
    entry_points={
        "console_scripts": [
            "wehrkraft=wehrkraft.cli:console_main",
        ],
    },
)
