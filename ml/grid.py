"""Derive georeferencing for archived rasters without changing a study manifest."""

import rasterio
from rasterio.warp import transform_bounds

from .acquire import OUT,load,save,sha


def publish_grid(folder=OUT):
    record=load(folder/"latest.json")
    if record["status"]!="ok" or record["hazard"]!="flood":
        raise ValueError("Successful flood study required")
    test,=[r for r in record["scenes"] if r["split"]=="test"]
    with rasterio.Env(GDAL_PAM_ENABLED="NO"):
        for layer in ("prediction.tif","truth.tif","uncertainty.tif"):
            path=folder/layer
            if sha(path)!=record["artifacts"][layer]:
                raise ValueError("Raster digest mismatch")
            with rasterio.open(path) as ds:
                if (ds.width,ds.height,ds.crs.to_string()) !=(test["width"],test["height"],test["crs"]):
                    raise ValueError("Output grid mismatch")
                bounds=transform_bounds(ds.crs,"EPSG:4326",*ds.bounds)
                if layer=="prediction.tif":
                    grid=bounds
                elif bounds!=grid:
                    raise ValueError("Layer bounds mismatch")
    save(folder/"grid.json",{"timestamp":record["timestamp"],"sha256":record["artifacts"]["prediction.tif"],"bounds":grid})
    return grid


if __name__=="__main__":
    print("Output bounds in WGS84",publish_grid())
