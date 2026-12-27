"""Makes the camera stills that Face Match looks at, from the arrest renders in frontend/assets:  python stills.py out/

Only for our own renders of people who don't exist. Never for a photo.
"""
import sys
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parents[2] / "frontend/assets"
DOWN = {5: -20, 8: -20, 10: 90, 11: 200, 12: -20}  # those whose head isn't where the others have it

if __name__ == "__main__":
    for n in range(1, 21):
        to, y = Path(sys.argv[1]) / str(n), 20 + DOWN.get(n, 0)
        to.mkdir(parents=True, exist_ok=True)
        Image.open(ASSETS / f"walk-{n}.jpg").convert("RGB").crop((460, y, 780, y + 400)).save(to / "still.jpg", quality=85)
