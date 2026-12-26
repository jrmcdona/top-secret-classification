# Joins each person's close crop to the full frame around it, then gives it the film look.
import numpy as np, sys
from PIL import Image, ImageFilter
from cast import CAST
R, O = (sys.argv + ['arrest/', '../../frontend/assets/'])[1:3]
load = lambda n: np.asarray(Image.open(f'{R}walk-{n}.png').convert('RGB'), float) / 255
for n in range(1, 21):
    a = load(n)
    if n > 2:
        base = load(2 if CAST[n]['f'] else 1); w = a.shape[1]; x = np.arange(w) / w
        m = np.clip((x - .262) / .05, 0, 1) * np.clip((.738 - x) / .05, 0, 1); a = base * (1 - m[None, :, None]) + a * m[None, :, None]
    b = np.asarray(Image.fromarray((a * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(14)), float) / 255
    a = a + .16 * np.clip(b - .3, 0, 1); a = np.clip((a - .02) * 1.3, 0, 1); a = .7 * a + .3 * a * a * (3 - 2 * a)
    h, w = a.shape[:2]; y, x = np.mgrid[0:1:h * 1j, 0:1:w * 1j]; lift = {5: .5, 8: .4, 10: .35, 11: .3, 12: .7, 14: .25, 17: .25, 19: .4}.get(n, 0)   # darker faces, a little more light
    a *= 1 + lift * np.exp(-((x - .49) / .10) ** 2 - ((y - .32) / .24) ** 2)[..., None]
    a += np.random.default_rng(n).normal(0, .013, a.shape[:2])[..., None]
    Image.fromarray((np.clip(a, 0, 1) * 255).astype('uint8')).save(f'{O}walk-{n}.jpg', quality=85, progressive=True)
