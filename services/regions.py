"""Enabled exercise districts and approximate weather query centres (lat, lon)."""

from typing import Literal, get_args

Region = Literal["Pune", "Mumbai", "Nagpur"]
REGIONS = get_args(Region)
CENTRES: dict[Region, tuple[float, float]] = {
    "Pune": (18.5204, 73.8567),
    "Mumbai": (19.076, 72.8777),
    "Nagpur": (21.1458, 79.0882),
}
