from setuptools import setup, find_packages

setup(
    name="hail",
    version="1.0.0",
    description="HAIL - A powerful CLI tool with 60+ commands. AI that does things on your computer.",
    long_description=open("README.md").read() if __import__("os").path.exists("README.md") else "",
    long_description_content_type="text/markdown",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "psutil>=5.9.0",
    ],
    extras_require={
        "cpu": [
            "transformers>=4.35.0",
            "torch>=2.0.0",
        ],
        "gpu": [
            "transformers>=4.35.0",
            "torch>=2.0.0",
            "accelerate>=0.24.0",
            "bitsandbytes>=0.41.0",
        ],
        "cluster": [
            "transformers>=4.35.0",
            "torch>=2.0.0",
            "accelerate>=0.24.0",
            "bitsandbytes>=0.41.0",
            "deepspeed>=0.12.0",
        ],
        "vector": [
            "sentence-transformers>=2.2.0",
            "faiss-cpu>=1.7.0",
        ],
        "network": [
            "zeroconf>=0.80.0",
        ],
        "all": [
            "transformers>=4.35.0",
            "torch>=2.0.0",
            "accelerate>=0.24.0",
            "bitsandbytes>=0.41.0",
            "sentence-transformers>=2.2.0",
            "faiss-cpu>=1.7.0",
            "zeroconf>=0.80.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "hail=hail.__main__:entry",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "Programming Language :: Python :: 3",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
    ],
)
