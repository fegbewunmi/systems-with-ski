"""Deskhand: a made-up enterprise agent product, small enough to read in one sitting.

It is the thing a vendor ships. The customer runs it inside their own Kubernetes cluster.
"""
import os

VERSION = os.environ.get("APP_VERSION", "dev")
