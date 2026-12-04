"""Report which Python libraries relevant to the ZEK pipeline are importable."""
import importlib

MODULES = [
    "numpy", "PIL", "trimesh", "bpy", "pygltflib", "scipy", "cv2", "skimage",
    "matplotlib", "pyrender", "moderngl", "OpenGL", "jsonschema", "imageio",
    "mapbox_earcut", "noise",
]

for name in MODULES:
    try:
        mod = importlib.import_module(name)
        print(f"{name:16s} OK {getattr(mod, '__version__', '')}")
    except Exception as exc:  # report every failure mode, not only ImportError
        print(f"{name:16s} MISSING ({type(exc).__name__})")
