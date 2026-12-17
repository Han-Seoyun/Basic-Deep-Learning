FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu torch==2.2.2
RUN pip install --no-cache-dir \
    dgl==1.1.3 dgllife==0.3.2 joblib==1.6.0 numpy==1.26.4 \
    pandas==3.0.6 psutil==7.2.2 rdkit==2025.9.6 \
    scikit-learn==1.9.1 scipy==1.17.1

ENV DGLBACKEND=pytorch
WORKDIR /submission
