# -*- coding: utf8 -*-
"""
CVM Prometheus Exporter
"""
from .config import SECRET_ID, SECRET_KEY, METRICS
from .api import get_cvm_instances, collect_all_metrics
from .metrics import generate_prometheus_metrics
from .server import MetricsServer

__version__ = "1.0.0"
