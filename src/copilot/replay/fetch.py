"""REMOVED — nothing to download.

The dataset is already present locally at ../clusterdata/. There is no fetch
step.

What IS needed is a one-time CSV -> Parquet conversion for Substrate B
(T-17). That belongs in replay/adapters/pai.py, not here, because it needs the
.header column names and the MVP filters.
"""
