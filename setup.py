"""Setup script for ToggleCraft Python SDK (for legacy compatibility)."""

from setuptools import find_packages, setup

# Read version from version.py
version = {}
with open("src/togglecraft/version.py") as f:
    exec(f.read(), version)

# Read long description from README
with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="togglecraft",
    version=version["__version__"],
    description="Python SDK for ToggleCraft feature flag management with SSE real-time streaming",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="ToggleCraft",
    author_email="support@togglecraft.io",
    url="https://github.com/togglecraft/python-sdk",
    project_urls={
        "Documentation": "https://github.com/togglecraft/python-sdk#readme",
        "Source": "https://github.com/togglecraft/python-sdk",
        "Tracker": "https://github.com/togglecraft/python-sdk/issues",
    },
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.8",
    install_requires=[
        "requests>=2.31.0",
        "sseclient-py>=1.8.0",
    ],
    extras_require={
        "redis": ["redis>=5.0.0"],
        "dev": [
            "pytest>=7.4.0",
            "pytest-cov>=4.1.0",
            "pytest-mock>=3.11.0",
            "black>=23.7.0",
            "flake8>=6.1.0",
            "mypy>=1.5.0",
            "isort>=5.12.0",
        ],
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Software Development :: Libraries",
        "Topic :: System :: Monitoring",
    ],
    keywords="feature-flags togglecraft sse real-time sdk",
    license="MIT",
    include_package_data=True,
    zip_safe=False,
)
